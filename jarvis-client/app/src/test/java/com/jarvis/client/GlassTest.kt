package com.jarvis.client

import androidx.compose.ui.graphics.Color
import com.jarvis.client.data.GlassLevel
import com.jarvis.client.data.GlassPref
import com.jarvis.client.net.AppSettingRoute
import com.jarvis.client.ui.theme.contrastRatio
import com.jarvis.client.widget.WidgetGlass
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The glass look (2026-12-19, WidgetGlass.kt): Off or On, on by default since 2026-12-24, on
 * the home screen widgets only (2026-12-22), and readable over any wallpaper.
 */
class GlassTest {

    @Test
    fun offByDefaultAndUnknownIsOff() {
        assertEquals(GlassPref.ON, com.jarvis.client.data.Look().glass)
        assertEquals(GlassPref.OFF, GlassPref.byId(null))
        assertEquals(GlassPref.OFF, GlassPref.byId("frosted"))
        assertEquals(GlassPref.ON, GlassPref.byId("on"))
    }

    @Test
    fun anOlderFullOrLiteChoiceReadsAsOn() {
        assertEquals(GlassPref.ON, GlassPref.byId("full"))
        assertEquals(GlassPref.ON, GlassPref.byId("lite"))
    }

    @Test
    fun chatReachesItWithTheTwoChoices() {
        val route = """{"intent":"app_setting","app_setting":{"key":"glass","value":"on"}}"""
        assertEquals(AppSettingRoute.Change("glass", "on"), AppSettingRoute.fromRoute(route))
        for (id in listOf("off", "on")) assertEquals(id, GlassPref.byId(id).id)
        for (id in listOf("low", "medium", "high")) assertEquals(id, GlassLevel.byId(id).id)
    }

    @Test
    fun widgetWordsStayReadableOverAnyWallpaper() {
        // The widgets' own word colours (ApprovalWidget, CalendarWidget,
        // HabitsWidget, QuickLinkWidget, a normal-contrast board widget).
        val words = listOf(Color(0xFFE6EEF7), Color(0xFF93A6BA), Color(0xFF63F7FF))
        for (level in GlassLevel.entries) {
            for (wallpaper in listOf(0xFFFFFF, 0x000000, 0x808080, 0xFFFF00)) {
                val g = WidgetGlass.worstGround(wallpaper, level)
                val ground = Color(0xFF000000.toInt() or g)
                for (w in words) {
                    val r = contrastRatio(w, ground)
                    assertTrue(
                        "${level.id}: widget words $w over wallpaper ${"%06X".format(wallpaper)}: ${"%.2f".format(r)}:1",
                        r >= 4.5f,
                    )
                }
            }
        }
    }

    @Test
    fun eachStrengthHasADrawableSayingWhatWidgetGlassSays() {
        val files = mapOf(GlassLevel.LOW to "widget_glass_low", GlassLevel.MEDIUM to "widget_glass",
            GlassLevel.HIGH to "widget_glass_high")
        for ((level, name) in files) {
            for (suffix in listOf("", "_round")) {
                val xml = listOf(
                    java.io.File("src/main/res/drawable/$name$suffix.xml"),
                    java.io.File("app/src/main/res/drawable/$name$suffix.xml"),
                ).first { it.exists() }.readText()
                val tint = "#%02X%06X".format(WidgetGlass.tintAlpha(level), WidgetGlass.TINT_RGB)
                assertTrue("$name$suffix tint $tint", xml.contains(tint))
                assertTrue(xml.contains("#%02XFFFFFF".format(WidgetGlass.SHEEN_ALPHA)))
            }
        }
    }

    @Test
    fun aStrengthIsKeptAndStepped() {
        assertEquals(GlassLevel.MEDIUM, com.jarvis.client.data.Look().glassLevel)
        assertEquals(GlassLevel.MEDIUM, GlassLevel.byId(null))
        assertEquals(GlassLevel.HIGH, GlassLevel.MEDIUM.step(more = true))
        assertEquals(GlassLevel.HIGH, GlassLevel.HIGH.step(more = true))
        assertEquals(GlassLevel.LOW, GlassLevel.MEDIUM.step(more = false))
    }
}
