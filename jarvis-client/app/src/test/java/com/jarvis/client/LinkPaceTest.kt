package com.jarvis.client

import com.jarvis.client.net.LinkPace
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class LinkPaceTest {
    @Test
    fun off_by_default_and_for_anything_unknown() {
        assertEquals("off", LinkPace.choice(null))
        assertEquals("off", LinkPace.choice("5m"))
        assertEquals(20, LinkPace.wanted("off", inSight = false, charging = false, live = false))
    }

    @Test
    fun only_an_idle_phone_on_battery_asks_for_fewer() {
        assertEquals(60, LinkPace.wanted("60s", inSight = false, charging = false, live = false))
        assertEquals(20, LinkPace.wanted("60s", inSight = true, charging = false, live = false))
        assertEquals(20, LinkPace.wanted("60s", inSight = false, charging = true, live = false))
        assertEquals(20, LinkPace.wanted("60s", inSight = false, charging = false, live = true))
    }

    @Test
    fun the_waits_grow_with_the_beat_and_the_socket_outlasts_the_stale_line() {
        assertEquals(70_000L, LinkPace.gapMs(20))
        assertEquals(150_000L, LinkPace.gapMs(60))
        for (pace in listOf(20, 45, 60, 120)) {
            assertTrue(LinkPace.readSeconds(pace) * 1_000L > LinkPace.gapMs(pace))
        }
    }
}
