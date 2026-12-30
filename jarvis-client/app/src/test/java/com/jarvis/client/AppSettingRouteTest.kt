package com.jarvis.client

import com.jarvis.client.data.FloatingIconSize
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
    fun readsTheSmallFloatingIconAndItsSize() {
        assertEquals(AppSettingRoute.Change("floating_icon", "on"), AppSettingRoute.fromRoute(route("floating_icon", "on")))
        assertEquals(AppSettingRoute.Change("floating_size", "bigger"), AppSettingRoute.fromRoute(route("floating_size", "bigger")))
        assertEquals(AppSettingRoute.Change("floating_size", "huge"), AppSettingRoute.fromRoute(route("floating_size", "huge")))
        assertNull(AppSettingRoute.fromRoute(route("floating_size", "extra_large")))
        assertNull(AppSettingRoute.fromRoute(route("floating_size", "300")))
        // Every named size the PC may send is one this phone has.
        val now = FloatingIconSize.MEDIUM
        for (value in AppSettingRoute.PHONE_KEYS.getValue("floating_size")) {
            if (value == "bigger" || value == "smaller") continue
            assertEquals(value, FloatingIconSize.forChat(value, now)?.wire)
        }
    }

    @Test
    fun floatingSizeAlreadyLinesSayWhichEnd() {
        assertTrue(AppSettingRoute.alreadyLine(AppSettingRoute.Change("floating_size", "bigger")).contains("as big as it goes"))
        assertTrue(AppSettingRoute.alreadyLine(AppSettingRoute.Change("floating_size", "smaller")).contains("as small as it goes"))
        assertEquals(
            "The small floating icon is already that size.",
            AppSettingRoute.alreadyLine(AppSettingRoute.Change("floating_size", "large")),
        )
        assertTrue(AppSettingRoute.FLOATING_ICON_NEEDS_OVERLAY.contains("draw over other apps"))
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
    fun textSizeMovesOneButtonOrToTheNearest() {
        assertEquals(1.10f, AppSettingRoute.nextTextScale("bigger", 1f))
        assertEquals(0.90f, AppSettingRoute.nextTextScale("smaller", 1f))
        assertEquals(null, AppSettingRoute.nextTextScale("bigger", 1.30f))
        assertEquals(null, AppSettingRoute.nextTextScale("smaller", 0.90f))
        assertEquals(1.20f, AppSettingRoute.nextTextScale("120", 1f))
        assertEquals("150 is more than this phone offers", 1.30f, AppSettingRoute.nextTextScale("150", 1f))
        assertEquals(null, AppSettingRoute.nextTextScale("100", 1f))
    }

    @Test
    fun alreadyLinesAreSaid() {
        assertEquals("That setting is already off.", AppSettingRoute.alreadyLine(AppSettingRoute.Change("app_lock", "off")))
        assertEquals("That theme is already on.", AppSettingRoute.alreadyLine(AppSettingRoute.Change("theme", "reactor")))
    }

    /** The three Quick Settings tiles (2026-12-24): every job the PC may send is a
     *  real one, or "none" to empty the slot. */
    @Test
    fun everyQuickTileJobIsOneThePhoneHas() {
        for (n in 1..3) {
            for (v in AppSettingRoute.PHONE_KEYS.getValue("quick_tile_$n")) {
                if (v == "none") assertNull(com.jarvis.client.data.TileAction.fromWire(v))
                else assertEquals(v, com.jarvis.client.data.TileAction.fromWire(v)?.wire)
            }
        }
        assertEquals(AppSettingRoute.Change("quick_tile_1", "timer"), AppSettingRoute.fromRoute(route("quick_tile_1", "timer")))
        assertNull(AppSettingRoute.fromRoute(route("quick_tile_4", "timer")))
        assertNull(AppSettingRoute.fromRoute(route("quick_tile_1", "approve")))
    }

    /** The phone's own voice, look and update settings (2026-12-20): every value the PC
     *  may send is one this phone's own setting really takes, so nothing is silently
     *  turned into a default. */
    @Test
    fun everyNewPhoneValueIsOneThePhoneKeeps() {
        for (v in AppSettingRoute.PHONE_KEYS.getValue("interrupt")) {
            assertTrue(v, com.jarvis.client.voice.LiveRules.INTERRUPT.any { it.id == v })
        }
        for (v in AppSettingRoute.PHONE_KEYS.getValue("live_talk_over")) {
            assertEquals(v, com.jarvis.client.voice.LiveRules.bargeStyle(v))
        }
        for (v in AppSettingRoute.PHONE_KEYS.getValue("haptics")) {
            assertEquals(v, com.jarvis.client.ui.HapticLevel.from(v).key)
        }
        for (v in AppSettingRoute.PHONE_KEYS.getValue("activity_panel")) {
            assertEquals(v, com.jarvis.client.data.ActivityPanelMode.fromWire(v).wire)
        }
        for (v in AppSettingRoute.PHONE_KEYS.getValue("idle_new")) {
            assertEquals(v, com.jarvis.client.net.ChatHistory.idleNewChoice(v))
        }
        for (v in AppSettingRoute.PHONE_KEYS.getValue("live_look")) {
            assertEquals(v, com.jarvis.client.ui.LiveLook.parse(v).key)
        }
        assertEquals(AppSettingRoute.Change("haptics", "off"), AppSettingRoute.fromRoute(route("haptics", "off")))
        assertNull(AppSettingRoute.fromRoute(route("haptics", "max")))
        assertEquals(AppSettingRoute.Change("update_checks", "off"), AppSettingRoute.fromRoute(route("update_checks", "off")))
        assertEquals("That setting is already set that way.",
            AppSettingRoute.alreadyLine(AppSettingRoute.Change("live_look", "full")))
    }

    @Test
    fun `undo that after a theme is read and only puts back an untouched theme`() {
        assertEquals(
            AppSettingRoute.Change("theme", "previous"),
            AppSettingRoute.fromRoute("""{"app_setting":{"key":"theme","value":"previous"}}"""),
        )
        val before = AppSettingRoute.ThemeBefore("reactor", false, "daylight")
        assertEquals(null, AppSettingRoute.themeUndoRefusal(before, "daylight", false))
        assertEquals(
            AppSettingRoute.THEME_MOVED_ON,
            AppSettingRoute.themeUndoRefusal(before, "contrast", false),
        )
        assertEquals(
            AppSettingRoute.NO_THEME_BEFORE,
            AppSettingRoute.themeUndoRefusal(null, "daylight", false),
        )
    }
}
