package com.jarvis.client

import androidx.compose.ui.graphics.Color
import com.jarvis.client.data.GlassPref
import com.jarvis.client.face.Palette
import com.jarvis.client.net.AppSettingRoute
import com.jarvis.client.ui.theme.GROUND_ACCENT_ALPHA
import com.jarvis.client.ui.theme.GROUND_SECOND_ALPHA
import com.jarvis.client.ui.theme.GlassMode
import com.jarvis.client.ui.theme.PANEL_ALPHA
import com.jarvis.client.ui.theme.Themes
import com.jarvis.client.ui.theme.contrastRatio
import com.jarvis.client.ui.theme.glassActive
import com.jarvis.client.ui.theme.glassWorstGround
import com.jarvis.client.widget.WidgetGlass
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The glass look (2026-12-19, Glass.kt, WidgetGlass.kt): off by default,
 * never on High Contrast, readable on every theme it dresses, and the same
 * numbers the desktop uses (jarvis-desktop/src/glass-look.js).
 */
class GlassTest {

    @Test
    fun offByDefaultAndUnknownIsOff() {
        assertEquals(GlassPref.OFF, com.jarvis.client.data.Look().glass)
        assertEquals(GlassPref.OFF, GlassPref.byId(null))
        assertEquals(GlassPref.OFF, GlassPref.byId("frosted"))
        assertEquals(GlassPref.LITE, GlassPref.byId("lite"))
        assertEquals(GlassPref.FULL, GlassPref.byId("full"))
        // The theme's enum is mapped from the store's by name (MainActivity).
        for (p in GlassPref.entries) assertEquals(p.name, GlassMode.valueOf(p.name).name)
    }

    @Test
    fun highContrastStaysSolidAndOffIsOff() {
        assertFalse(glassActive(Themes.CONTRAST, GlassMode.FULL))
        assertFalse(glassActive(Themes.CONTRAST, GlassMode.LITE))
        for (t in listOf(Themes.REACTOR, Themes.DAYLIGHT)) {
            assertFalse(glassActive(t, GlassMode.OFF))
            assertTrue(glassActive(t, GlassMode.FULL))
            assertTrue(glassActive(t, GlassMode.LITE))
        }
    }

    @Test
    fun everyTextTierStaysReadableOnAGlassPanel() {
        // Every colour the accent can be (it follows the face's idle colour),
        // at the field's strongest, and the bare page: each text tier still
        // clears 4.5:1 on the see-through panel.
        for (t in listOf(Themes.REACTOR, Themes.DAYLIGHT)) {
            for (accent in Palette.byId.values) {
                for (ground in glassWorstGround(t, accent)) {
                    for (tier in listOf(t.textHi, t.textMid, t.textLo)) {
                        val r = contrastRatio(tier, ground)
                        assertTrue("${t.id}: $tier on $ground is ${"%.2f".format(r)}:1", r >= 4.5f)
                    }
                }
            }
        }
    }

    @Test
    fun theDesktopUsesTheSameNumbers() {
        val js = java.io.File("../../jarvis-desktop/src/glass-look.js").takeIf { it.exists() }
            ?: java.io.File("../jarvis-desktop/src/glass-look.js")
        val src = js.readText()
        assertTrue(src.contains("panelMix: $PANEL_ALPHA,"))
        assertTrue(src.contains("groundAccent: $GROUND_ACCENT_ALPHA,"))
        assertTrue(src.contains("groundInfo: $GROUND_SECOND_ALPHA,"))
    }

    @Test
    fun chatReachesItWithTheThreeChoices() {
        val route = """{"intent":"app_setting","app_setting":{"key":"glass","value":"lite"}}"""
        assertEquals(AppSettingRoute.Change("glass", "lite"), AppSettingRoute.fromRoute(route))
        for (id in AppSettingRoute.PHONE_KEYS.getValue("glass")) assertEquals(id, GlassPref.byId(id).id)
    }

    @Test
    fun widgetWordsStayReadableOverAnyWallpaper() {
        // The widgets' own word colours (ApprovalWidget, CalendarWidget,
        // HabitsWidget, QuickLinkWidget, a normal-contrast board widget).
        val words = listOf(Color(0xFFE6EEF7), Color(0xFF93A6BA), Color(0xFF63F7FF))
        for (wallpaper in listOf(0xFFFFFF, 0x000000, 0x808080, 0xFFFF00)) {
            val g = WidgetGlass.worstGround(wallpaper)
            val ground = Color(0xFF000000.toInt() or g)
            for (w in words) {
                val r = contrastRatio(w, ground)
                assertTrue("widget words $w over wallpaper ${"%06X".format(wallpaper)}: ${"%.2f".format(r)}:1", r >= 4.5f)
            }
        }
    }

    @Test
    fun theWidgetDrawableSaysWhatWidgetGlassSays() {
        val xml = listOf(
            java.io.File("src/main/res/drawable/widget_glass.xml"),
            java.io.File("app/src/main/res/drawable/widget_glass.xml"),
        ).first { it.exists() }.readText()
        val tint = "#%02X%06X".format(WidgetGlass.TINT_ALPHA, WidgetGlass.TINT_RGB)
        assertTrue("tint $tint", xml.contains(tint))
        assertTrue(xml.contains("#%02XFFFFFF".format(WidgetGlass.SHEEN_ALPHA)))
    }
}
