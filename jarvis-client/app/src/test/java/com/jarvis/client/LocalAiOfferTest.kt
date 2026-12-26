package com.jarvis.client

import com.jarvis.client.localai.LocalAiOffer
import com.jarvis.client.net.PlainErrors
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** The Local AI button under "Your PC isn't answering" (localai/LocalAiOffer.kt). */
class LocalAiOfferTest {
    @Test
    fun `it shows only for an unreachable PC with Local AI already on`() {
        for (kind in listOf("pc_unreachable", "jarvis_not_running", "name_not_found", "device_offline", "connection_dropped")) {
            assertTrue(kind, LocalAiOffer.shows(kind, localAiOn = true))
            assertFalse("$kind with the switch off", LocalAiOffer.shows(kind, localAiOn = false))
        }
    }

    @Test
    fun `it never shows for a problem that is not an unreachable PC`() {
        for (kind in listOf("token_wrong", "not_paired", "backend_too_old", "model_missing", "server_error", "timeout", "link_stale")) {
            assertFalse(kind, LocalAiOffer.shows(kind, localAiOn = true))
        }
        assertFalse(LocalAiOffer.shows(null, localAiOn = true))
    }

    @Test
    fun `with Local AI off an unreachable PC offers to set it up`() {
        assertTrue(LocalAiOffer.showsSetup("pc_unreachable", localAiOn = false))
        assertFalse(LocalAiOffer.showsSetup("pc_unreachable", localAiOn = true))
        assertFalse(LocalAiOffer.showsSetup("token_wrong", localAiOn = false))
        assertFalse(LocalAiOffer.showsSetup(null, localAiOn = false))
        assertTrue(LocalAiOffer.SETUP_LINE.contains("nothing turns on or downloads"))
    }

    @Test
    fun `every kind it names is a real failure kind`() {
        for (kind in listOf("pc_unreachable", "jarvis_not_running", "name_not_found", "device_offline", "connection_dropped")) {
            assertTrue(kind, PlainErrors.KINDS.containsKey(kind))
        }
    }

    @Test
    fun `the words say it is a separate chat and not Atlas on the PC`() {
        assertTrue(LocalAiOffer.LINE.contains("not Atlas on your PC"))
        assertEquals("Use the model on this phone instead", LocalAiOffer.BUTTON)
    }
}

/** Field test 2026-12-10: Send was greyed while the PC was down, so the phone fallback never ran. */
class PhoneFallbackSendTest {
    @Test
    fun `send is allowed without a link only when Local AI is on`() {
        assertTrue(com.jarvis.client.localai.PhoneFallbackPolicy.sendsWithoutLink(linkUp = false, localAiOn = true))
        assertFalse(com.jarvis.client.localai.PhoneFallbackPolicy.sendsWithoutLink(linkUp = false, localAiOn = false))
        assertFalse(com.jarvis.client.localai.PhoneFallbackPolicy.sendsWithoutLink(linkUp = true, localAiOn = true))
    }

    @Test
    fun `both send boxes use the fallback rule and the held line says the phone will try`() {
        val home = java.io.File("src/main/java/com/jarvis/client/ui/screens/HomeScreen.kt").readText()
        assertEquals(2, Regex("sendsWithoutLink\\(false").findAll(home).count())
        assertTrue(home.contains("PhoneFallbackWords.HELD_LINE"))
        assertTrue(com.jarvis.client.localai.PhoneFallbackWords.HELD_LINE.contains("this phone"))
    }

    @Test
    fun `the local AI list follows new chat words`() {
        val s = com.jarvis.client.localai.LocalAiScroll
        assertFalse(s.shouldFollow(false, 2, "", false))
        assertFalse(s.shouldFollow(true, 0, "", false))
        assertTrue(s.shouldFollow(true, 2, "", false))
        assertTrue(s.shouldFollow(true, 0, "", true))
        assertTrue(s.followKey(2, 0, false) != s.followKey(3, 0, false))
        assertTrue(s.followKey(2, 5, true) != s.followKey(2, 9, true))
    }
}
