package com.jarvis.client

import androidx.compose.ui.graphics.Color
import com.jarvis.client.net.AppSettingRoute
import com.jarvis.client.ui.theme.Chrome
import com.jarvis.client.ui.theme.GlassChoice
import com.jarvis.client.ui.theme.Liquid
import com.jarvis.client.ui.theme.LiquidGlass
import com.jarvis.client.ui.theme.paneTint
import com.jarvis.client.ui.theme.Themes
import com.jarvis.client.ui.theme.relativeLuminance
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** The Liquid Glass theme (ui/theme/Liquid.kt): off to start, and readable at every step. */
class LiquidGlassTest {

    @Test
    fun offToStartHalfwayClear() {
        val look = com.jarvis.client.data.Look()
        assertFalse(look.liquid)
        assertEquals(50, look.liquidClear)
        assertEquals(100, look.copy(liquidClear = 900).clamped().liquidClear)
        assertEquals(0, look.copy(liquidClear = -5).clamped().liquidClear)
    }

    @Test
    fun theSliderStepsAndStops() {
        assertEquals(75, LiquidGlass.step(50, more = true))
        assertEquals(25, LiquidGlass.step(50, more = false))
        assertEquals(100, LiquidGlass.step(90, more = true))
        assertEquals(0, LiquidGlass.step(0, more = false))
        assertTrue(LiquidGlass.cardKeep(100) < LiquidGlass.cardKeep(0))
    }

    @Test
    fun theChatRouteIsRead() {
        val route = """{"intent":"app_setting","app_setting":{"key":"aurora_glass","value":"more"}}"""
        assertEquals(AppSettingRoute.Change("aurora_glass", "more"), AppSettingRoute.fromRoute(route))
    }

    @Test
    fun liquidGlassIsOffAndNeverOnWithAurora() {
        val look = com.jarvis.client.data.Look()
        assertFalse(look.clearGlass)
        val both = look.copy(liquid = true, clearGlass = true).clamped()
        assertTrue(both.clearGlass)
        assertFalse(both.liquid)
        val route = """{"intent":"app_setting","app_setting":{"key":"liquid_glass","value":"on"}}"""
        assertEquals(AppSettingRoute.Change("liquid_glass", "on"), AppSettingRoute.fromRoute(route))
    }

    @Test
    fun oneNumberSetsThePaceAndStillMeansNone() {
        assertEquals(1100, LiquidGlass.millis(LiquidGlass.TOUCH_MS, Liquid(bend = true)))
        assertEquals(2200, LiquidGlass.millis(LiquidGlass.TOUCH_MS, Liquid(bend = true, slow = 2f)))
        assertEquals(0, LiquidGlass.millis(LiquidGlass.TOUCH_MS, Liquid(bend = true, still = true)))
    }

    @Test
    fun tabLabelsStayReadableOnTheClearestPane() {
        val accents = listOf(Color(0xFF38F0FF), Color(0xFFFFFFFF), Color(0xFF00697F))
        for (theme in Themes.ALL.filter { it.id != Themes.CONTRAST.id }) {
            for (clear in 0..100 step 5) {
                val read = LiquidGlass.readable(theme, clear)
                for (accent in accents) {
                    if (!theme.dark && relativeLuminance(accent) > 0.3f) continue
                    // Both bands crossing right behind the label.
                    val ground = over(
                        accent,
                        over(theme.cloudInk, theme.surface0, LiquidGlass.BAND_PEAK),
                        LiquidGlass.BAND_PEAK,
                    )
                    val tint = paneTint(theme.surface1, accent, clear)
                    val pane = over(tint.copy(alpha = 1f), ground, tint.alpha)
                    val r = ratio(read.textMid, pane)
                    assertTrue("${theme.id} at $clear: tab label is $r", r >= 4.5f)
                }
            }
        }
    }

    @Test
    fun oneChoiceAndOneSliderCoverTheOldControls() {
        val look = com.jarvis.client.data.Look()
        assertEquals(GlassChoice.FROSTED, look.glassChoice)
        for (choice in GlassChoice.entries) assertEquals(choice, look.withGlass(choice).glassChoice)
        assertEquals(com.jarvis.client.data.GlassLevel.HIGH, look.withSeeThrough(80).glassLevel)
        assertEquals(com.jarvis.client.data.GlassLevel.LOW, look.withSeeThrough(20).glassLevel)
        for (level in com.jarvis.client.data.GlassLevel.entries) {
            assertEquals(level, com.jarvis.client.data.GlassLevel.at(level.seeThrough))
        }
    }

    private fun over(top: Color, under: Color, alpha: Float) = Color(
        red = top.red * alpha + under.red * (1 - alpha),
        green = top.green * alpha + under.green * (1 - alpha),
        blue = top.blue * alpha + under.blue * (1 - alpha),
    )

    private fun ratio(a: Color, b: Color): Float {
        val x = relativeLuminance(a) + 0.05f
        val y = relativeLuminance(b) + 0.05f
        return if (x > y) x / y else y / x
    }

    /** Both pools on top of each other under a card: more than any real spot gets. */
    private fun worstCard(chrome: Chrome, clear: Int, accent: Color): Color {
        val field = over(chrome.cloudInk, over(accent, chrome.surface0, LiquidGlass.ACCENT_PEAK), LiquidGlass.VIOLET_PEAK)
        return over(chrome.surface1, field, LiquidGlass.cardKeep(clear))
    }

    @Test
    fun everyTextTierStaysReadableAtEveryStep() {
        // The brightest and the darkest accents an owner's face colour can give.
        val accents = listOf(Color(0xFF38F0FF), Color(0xFFFFFFFF), Color(0xFF00697F))
        for (theme in Themes.ALL.filter { it.id != Themes.CONTRAST.id }) {
            for (clear in 0..100 step 5) {
                val read = LiquidGlass.readable(theme, clear)
                for (accent in accents) {
                    // The accent follows the theme: pale accents are for dark themes only.
                    if (!theme.dark && relativeLuminance(accent) > 0.3f) continue
                    val card = worstCard(theme, clear, accent)
                    for ((name, ink) in listOf("hi" to read.textHi, "mid" to read.textMid, "lo" to read.textLo)) {
                        val r = ratio(ink, card)
                        assertTrue("${theme.id} at $clear: $name is $r", r >= 4.5f)
                    }
                }
            }
        }
    }
}
