package com.jarvis.client

import com.jarvis.client.net.PlainErrors
import com.jarvis.client.offline.PcWaitWords
import org.junit.Assert.assertEquals
import org.junit.Test

class OfflineRoundTwoTest {
    @Test
    fun removingAKeptMessageTakesItsLineOffTheAnswer() {
        for (auto in listOf(true, false)) {
            assertEquals("63.", PcWaitWords.unkept("63.\n\n${PcWaitWords.saved(auto)}"))
            assertEquals(PcWaitWords.REMOVED, PcWaitWords.unkept(PcWaitWords.saved(auto)))
        }
        assertEquals("63.", PcWaitWords.unkept("63."))
    }

    @Test
    fun aSectionIsShortOnlyWhileTheLinkIsDown() {
        assertEquals("long advice", PlainErrors.sectionReason("long advice", linkUp = true))
        assertEquals(PlainErrors.SECTION_LINK_DOWN, PlainErrors.sectionReason("long advice", linkUp = false))
    }
}
