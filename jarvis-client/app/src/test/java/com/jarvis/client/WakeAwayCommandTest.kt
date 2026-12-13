package com.jarvis.client

import com.jarvis.client.voice.WakeAwayCommand
import com.jarvis.client.voice.WakeAwayCommand.Change
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * "Listen while my PC is off" by chat and by voice/Live - the owner's answer of
 * 2026-12-13 ("make this a setting too"), on a plain JVM. The phone answers
 * these itself, so they work while the PC is off and a model answer can never
 * toggle the switch.
 */
class WakeAwayCommandTest {

    @Test
    fun `the owner's on sentences turn it on`() {
        for (said in listOf(
            "listen while my PC is off",
            "Listen when the computer is off.",
            "keep listening while my pc is off",
            "Hey Atlas, listen while my PC is off",
            "atlas listen even when my pc is off",
        )) assertEquals(said, Change.ON, WakeAwayCommand.command(said))
    }

    @Test
    fun `the owner's off sentences turn it off`() {
        for (said in listOf(
            "don't listen while my PC is off",
            "don’t listen while my pc is off",
            "dont listen when the pc is off",
            "stop listening while my computer is off",
            "Hey Atlas: do not listen while my PC is off!",
        )) assertEquals(said, Change.OFF, WakeAwayCommand.command(said))
    }

    @Test
    fun `the state question is answered, not changed`() {
        assertEquals(Change.ASK, WakeAwayCommand.command("Do you listen while my PC is off?"))
        assertEquals(Change.ASK, WakeAwayCommand.command("does this phone listen when the pc is off"))
    }

    @Test
    fun `ordinary sentences are never taken`() {
        for (said in listOf(
            "",
            "   ",
            "why is my pc off",
            "listen to this song while my pc is off",
            "can you tell me what happens when my pc is off",
            "hey atlas",
            "listen",
        )) assertNull(said, WakeAwayCommand.command(said))
    }

    @Test
    fun `the state line says which way it is and how to change it`() {
        assertTrue(WakeAwayCommand.stateLine(true).startsWith("Yes"))
        assertTrue(WakeAwayCommand.stateLine(false).startsWith("No"))
        assertTrue(WakeAwayCommand.SAID_ON.contains("Nothing is sent"))
    }
}
