package com.jarvis.client

import com.jarvis.client.ui.parts.SlashCommands
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class SlashCommandsTest {
    @Test
    fun `a slash alone lists every shortcut`() {
        assertEquals(SlashCommands.ALL, SlashCommands.matches("/"))
    }

    @Test
    fun `more letters narrow the list`() {
        assertEquals(listOf("/remind", "/reminders"), SlashCommands.matches("/Rem").map { it.command })
    }

    @Test
    fun `ordinary words never open it`() {
        for (plain in listOf("", "hello", "1/2", "/remind me", "/etc/hosts", " /")) {
            assertTrue(plain, SlashCommands.matches(plain).isEmpty())
        }
    }
}
