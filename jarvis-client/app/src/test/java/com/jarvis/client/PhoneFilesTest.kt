package com.jarvis.client

import com.jarvis.client.net.PhoneFiles
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class PhoneFilesTest {
    @Test
    fun asksWhenNoFileIsNamed() {
        assertEquals("", PhoneFiles.command("Send a file to my PC.")?.query)
        assertEquals("", PhoneFiles.command("can you send a file from my phone to my computer?")?.query)
    }

    @Test
    fun readsTheName() {
        assertEquals("budget.xlsx", PhoneFiles.command("send budget.xlsx to my pc")?.query)
        assertEquals("tax", PhoneFiles.command("send the tax file to my desktop")?.query)
        assertEquals("lease", PhoneFiles.command("send my lease from my phone to my pc")?.query)
    }

    @Test
    fun leavesOtherSentencesAlone() {
        assertNull(PhoneFiles.command("send this photo to my pc"))
        assertNull(PhoneFiles.command("send the meeting notes to my pc"))
        assertNull(PhoneFiles.command("send a message to my pc"))
        assertNull(PhoneFiles.command("can I send files to my pc"))
        assertNull(PhoneFiles.command("send budget.xlsx to my phone"))
    }

    @Test
    fun matchesEveryWordOfTheName() {
        assertTrue(PhoneFiles.matches("Download/Tax return 2025.pdf", "tax 2025"))
        assertFalse(PhoneFiles.matches("Download/Tax return 2025.pdf", "tax 2026"))
    }
}
