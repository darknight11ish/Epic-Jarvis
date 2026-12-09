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
