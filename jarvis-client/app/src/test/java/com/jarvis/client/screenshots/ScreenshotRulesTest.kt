package com.jarvis.client.screenshots

import com.jarvis.client.cloud.CloudPrivacy
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ScreenshotRulesTest {

    @Test
    fun `passwords, keys and card numbers are hidden`() {
        val got = ScreenshotSecrets.hide(
            "Password: hunter2\nCard 4111 1111 1111 1111\nkey sk-abcdefghij1234567890\nParking code 4417",
        )
        assertFalse(got.contains("hunter2"))
        assertFalse(got.contains("4111"))
        assertFalse(got.contains("abcdefghij"))
        assertTrue(got.contains("Parking code 4417"))
    }

    @Test
    fun `screenshot words are known, so the free cloud never gets them`() {
        val prints = ScreenshotPrints(
            listOf(Shot(1, "a.png", 0, 1, "Parking code 4417\nYour space is level three near the north stairs")),
        )
        assertTrue(prints.carries("what is parking code 4417"))
        assertTrue(prints.carries("your space is level three near the north stairs, ok?"))
        assertFalse(prints.carries("how does a heat pump work"))
    }

    @Test
    fun `a question about screenshots never goes to the free cloud`() {
        assertNotNull(CloudPrivacy.reason("what did that screenshot say"))
    }

    @Test
    fun `the owner's words are read as screenshot requests`() {
        assertEquals(
            ScreenshotCommand.Asked.Search("the parking code"),
            ScreenshotCommand.parse("Search my screenshots for the parking code."),
        )
        assertEquals(ScreenshotCommand.Asked.Show(Kind.RECEIPT), ScreenshotCommand.parse("show my receipt screenshots"))
        assertEquals(ScreenshotCommand.Asked.Show(null), ScreenshotCommand.parse("open my screenshots"))
        assertEquals(ScreenshotCommand.Asked.ReadNew, ScreenshotCommand.parse("read my screenshots"))
        assertEquals(ScreenshotCommand.Asked.Forget, ScreenshotCommand.parse("forget my screenshot words"))
    }

    @Test
    fun `the PC's screenshots and other words are left alone`() {
        assertNull(ScreenshotCommand.parse("search my PC screenshots for the parking code"))
        assertNull(ScreenshotCommand.parse("how do I take a screenshot"))
        assertNull(ScreenshotCommand.parse("read my messages"))
    }
}
