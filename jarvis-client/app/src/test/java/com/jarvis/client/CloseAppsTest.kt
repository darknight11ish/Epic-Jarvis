package com.jarvis.client

import com.jarvis.client.net.CloseApps
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class CloseAppsTest {
    private fun obj(s: String) = Json.parseToJsonElement(s) as JsonObject

    @Test
    fun the_ring_has_an_id_and_goes_stale() {
        val ring = CloseApps.parseRing(obj("""{"id":"c0123456789ab","at":1000.0}"""))!!
        assertTrue(CloseApps.fresh(ring, 1060.0))
        assertFalse(CloseApps.fresh(ring, 1000.0 + CloseApps.FRESH_SECONDS + 1))
        assertNull(CloseApps.parseRing(obj("""{"id":"rm -rf","at":1}""")))
    }

    @Test
    fun some_apps_are_never_closed() {
        listOf(
            "android", "com.android.systemui", "com.android.settings", "com.jarvis.client",
            "com.google.android.gms", "com.google.android.apps.nexuslauncher",
            "com.google.android.inputmethod.latin", "com.tailscale.ipn", CloseApps.SHIZUKU_PACKAGE,
        ).forEach { assertNotNull(it, CloseApps.never(it)) }
        assertNull(CloseApps.never("com.spotify.music"))
    }

    @Test
    fun only_a_package_name_can_reach_the_command() {
        assertTrue(CloseApps.isPackage("com.spotify.music"))
        listOf("com.a; reboot", "a b.c", "-a.b", "com.a\nreboot", "nodots", "")
            .forEach { assertFalse(it, CloseApps.isPackage(it)) }
    }

    @Test
    fun a_job_keeps_only_real_rows() {
        val apps = CloseApps.apps(
            obj("""{"apps":[{"name":"Spotify","package":"com.spotify.music"},{"name":"x","package":"no"}]}"""),
        )
        assertEquals(listOf(CloseApps.App("Spotify", "com.spotify.music")), apps)
    }

    @Test
    fun the_report_says_what_happened() {
        val app = CloseApps.App("Spotify", "com.spotify.music")
        val other = CloseApps.App("Maps", "com.google.android.apps.maps")
        val sent = obj(CloseApps.report("c0123456789ab", listOf(app to "", other to "No.")))
        assertEquals("""["Spotify"]""", sent["closed"].toString())
        assertEquals("""[{"name":"Maps","why":"No."}]""", sent["failed"].toString())
    }
}
