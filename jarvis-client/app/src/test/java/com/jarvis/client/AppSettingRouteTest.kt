package com.jarvis.client

import com.jarvis.client.data.PipMode
import com.jarvis.client.data.Security
import com.jarvis.client.data.SecurityRules
import com.jarvis.client.net.AppSettingRoute
import com.jarvis.client.ui.theme.Themes
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** "Turn off the app lock", "switch to the light theme" by chat or Live (2026-12-12). */
class AppSettingRouteTest {
    private fun route(key: String, value: String) =
        """{"intent":"app_setting","app_setting":{"key":"$key","value":"$value"}}"""

    @Test
    fun readsThisPhonesOwnKeys() {
        assertEquals(AppSettingRoute.Change("app_lock", "off"), AppSettingRoute.fromRoute(route("app_lock", "off")))
        assertEquals(AppSettingRoute.Change("theme", "daylight"), AppSettingRoute.fromRoute(route("theme", "daylight")))
        assertEquals(AppSettingRoute.Change("pip", "live"), AppSettingRoute.fromRoute(route("pip", "live")))
    }

    @Test
    fun ignoresThePcsKeysOddValuesAndJunk() {
        assertNull(AppSettingRoute.fromRoute(route("floating_face", "on")))
        assertNull(AppSettingRoute.fromRoute(route("progress_box", "on")))
        assertNull(AppSettingRoute.fromRoute(route("app_lock", "maybe")))
        assertNull(AppSettingRoute.fromRoute(route("theme", "deep-space")))
        assertNull(AppSettingRoute.fromRoute("""{"app_setting":"app_lock"}"""))
        assertNull(AppSettingRoute.fromRoute("not json"))
        assertNull(AppSettingRoute.fromRoute(null))
    }

    @Test
    fun everyThemeAndPipValueIsOneThePhoneShips() {
        for (id in AppSettingRoute.PHONE_KEYS.getValue("theme")) assertEquals(id, Themes.byId(id).id)
        for (wire in AppSettingRoute.PHONE_KEYS.getValue("pip")) {
            assertTrue(wire, PipMode.entries.any { it.wire == wire })
        }
    }

    @Test
    fun theSecurityChangesThatLoosenStillAskFirst() {
        val strict = Security(appLock = true, privateLists = true, swipeDecides = false)
        assertTrue(SecurityRules.loosens(strict, strict.copy(appLock = false)))
        assertTrue(SecurityRules.loosens(strict, strict.copy(privateLists = false)))
        assertTrue(SecurityRules.loosens(strict, strict.copy(swipeDecides = true)))
        val loose = Security(appLock = false, privateLists = false, swipeDecides = true)
        assertFalse(SecurityRules.loosens(loose, loose.copy(appLock = true)))
        assertFalse(SecurityRules.loosens(loose, loose.copy(privateLists = true)))
        assertFalse(SecurityRules.loosens(loose, loose.copy(swipeDecides = false)))
    }

    @Test
    fun alreadyLinesAreSaid() {
        assertEquals("That setting is already off.", AppSettingRoute.alreadyLine(AppSettingRoute.Change("app_lock", "off")))
        assertEquals("That theme is already on.", AppSettingRoute.alreadyLine(AppSettingRoute.Change("theme", "reactor")))
    }
}
