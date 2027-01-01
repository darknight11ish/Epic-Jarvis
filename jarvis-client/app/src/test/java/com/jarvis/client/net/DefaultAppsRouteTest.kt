package com.jarvis.client.net

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class DefaultAppsRouteTest {
    private val header =
        """{"quick":"trip","default_apps":{"do":"directions","stops":["Riverside Library","Oak Station"],"mode":"walking","app":"waze"}}"""

    @Test
    fun readsTheStops() {
        val got = DefaultAppsRoute.fromRoute(header)!!
        assertEquals(listOf("Riverside Library", "Oak Station"), got.stops)
        assertEquals("walking", got.mode)
        assertEquals("waze", got.app)
    }

    @Test
    fun anythingMalformedIsSilence() {
        assertNull(DefaultAppsRoute.fromRoute(null))
        assertNull(DefaultAppsRoute.fromRoute("not json"))
        assertNull(DefaultAppsRoute.fromRoute("""{"default_apps":{"do":"wipe"}}"""))
        assertNull(DefaultAppsRoute.fromRoute("""{"default_apps":{"do":"directions","stops":[]}}"""))
        assertNull(DefaultAppsRoute.fromRoute("""{"default_apps":{"do":"open","category":"bank"}}"""))
    }

    @Test
    fun theLastStopIsTheDestination() {
        assertEquals(
            "https://www.google.com/maps/dir/?api=1&destination=C%26D&travelmode=driving&waypoints=A%20B%7CE",
            DefaultAppsRoute.mapsUrl(listOf("A B", "E", "C&D"), "driving"),
        )
    }

    @Test
    fun onlyGoogleMapsTakesSeveralStops() {
        val stops = listOf("A", "B")
        val google = DefaultAppsRoute.plan(DefaultAppsRoute.GOOGLE_MAPS, "Maps", stops, "driving")
        assertTrue("waypoints=A" in google.address)
        assertEquals("", google.note)
        val other = DefaultAppsRoute.plan("com.example.maps", "Other Maps", stops, "driving")
        assertEquals("geo:0,0?q=A", other.address)
        assertEquals("Other Maps takes one place from Atlas, so only A is opened. Still to go: B.", other.note)
        assertEquals("", DefaultAppsRoute.plan("com.example.maps", "Other Maps", listOf("A"), "driving").note)
    }
}
