package com.jarvis.client

import com.jarvis.client.data.Look
import com.jarvis.client.net.AppSettingRoute
import com.jarvis.client.ui.NavTabs
import com.jarvis.client.ui.TabDots
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Dots on the tabs row and thumbs under answers (2026-12-19): on by default since 2026-12-24, and only where something waits. */
class TabDotsTest {

    @Test
    fun bothOffByDefaultAndReachableByChat() {
        assertTrue(Look().tabDots)
        assertFalse(Look().answerThumbs)
        assertEquals(listOf("on", "off"), AppSettingRoute.PHONE_KEYS.getValue("tab_dots"))
        assertEquals(listOf("on", "off"), AppSettingRoute.PHONE_KEYS.getValue("answer_thumbs"))
    }

    @Test
    fun noDotsWhileOff() {
        assertTrue(TabDots.dotted(enabled = false, pendingCards = 3, attention = 2, liveOn = true).isEmpty())
    }

    @Test
    fun jobsWhenSomethingWaitsAndLiveWhileLiveIsOn() {
        assertEquals(setOf(NavTabs.JOBS), TabDots.dotted(true, pendingCards = 1, attention = 0, liveOn = false))
        assertEquals(setOf(NavTabs.JOBS), TabDots.dotted(true, pendingCards = 0, attention = 2, liveOn = false))
        assertEquals(setOf(NavTabs.LIVE), TabDots.dotted(true, pendingCards = 0, attention = 0, liveOn = true))
        assertTrue(TabDots.dotted(true, 0, 0, false).isEmpty())
        for (tab in TabDots.dotted(true, 1, 1, true)) assertTrue(TabDots.spoken(tab).isNotEmpty())
    }
}
