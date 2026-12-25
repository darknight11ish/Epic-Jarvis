package com.jarvis.client.net

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PcRestartTest {
    @Test
    fun `a new start number is a restart`() {
        assertTrue(PcRestart.restarted("aaaa", "bbbb"))
    }

    @Test
    fun `the same number, an older PC or a first hello is not`() {
        assertFalse(PcRestart.restarted("aaaa", "aaaa"))
        assertFalse(PcRestart.restarted(null, "aaaa"))
        assertFalse(PcRestart.restarted("aaaa", null))
        assertFalse(PcRestart.restarted("", ""))
    }
}
