package com.jarvis.client.net

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ScreenFitTest {
    @Test
    fun aTurnedPhoneIsShortAndAnUprightOneIsNot() {
        assertTrue(ScreenFit.isShort(360))
        assertFalse(ScreenFit.isShort(800))
        // An unknown height (0) is not treated as short.
        assertFalse(ScreenFit.isShort(0))
    }

    @Test
    fun starterLinesMakeWayForAWaitingCard() {
        assertTrue(ScreenFit.showStarterLines(waitingCards = 0, heightDp = 800))
        assertFalse(ScreenFit.showStarterLines(waitingCards = 1, heightDp = 800))
        assertFalse(ScreenFit.showStarterLines(waitingCards = 0, heightDp = 360))
    }
}
