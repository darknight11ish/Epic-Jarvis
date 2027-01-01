package com.jarvis.client

import com.jarvis.client.net.AppSettingRoute
import com.jarvis.client.ui.theme.RibbonFrame
import com.jarvis.client.ui.theme.StartupColour
import com.jarvis.client.ui.theme.StartupStyle
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Test
import java.io.File

class StartupStyleTest {
    @Test
    fun `the Atlas icon unless another was saved, each at its own speed`() {
        assertEquals(StartupStyle.RIBBON, StartupStyle.byId(null))
        assertEquals(StartupStyle.OFF, StartupStyle.byId("off"))
        assertEquals(3000, StartupStyle.durationMs(StartupStyle.speed(0f, StartupStyle.RIBBON)))
        assertEquals(1800, StartupStyle.durationMs(StartupStyle.speed(0f, StartupStyle.SKY)))
    }

    @Test
    fun `speed by asking`() {
        assertEquals(1.5f, StartupStyle.chosenSpeed("x150", 0f, StartupStyle.RIBBON))
        assertEquals(0.5f, StartupStyle.chosenSpeed("faster", 0f, StartupStyle.RIBBON))
        assertEquals(0.25f, StartupStyle.chosenSpeed("slower", 0.25f, StartupStyle.SKY))
        assertEquals(0f, StartupStyle.chosenSpeed("default", 2f, StartupStyle.SKY))
    }

    @Test
    fun `a new colour is never the last one`() {
        for (last in 0..9) assertNotEquals(last.mod(5), StartupColour.next(last))
    }

    @Test
    fun `the ribbon starts empty and ends whole, then gone`() {
        assertEquals(0f, RibbonFrame.at(0f).left)
        assertEquals(1.12f, RibbonFrame.at(0.84f).bar, 0.001f)
        assertEquals(0f, RibbonFrame.at(1f).alpha, 0.001f)
    }

    @Test
    fun `it holds on the finished picture until the app is ready`() {
        var share = 0f
        repeat(500) { share = StartupStyle.advance(share, 10f, 3000, false) }
        assertEquals(StartupStyle.HOLD_AT, share)
        assertEquals(1f, RibbonFrame.at(share).alpha)
        repeat(50) { share = StartupStyle.advance(share, 10f, 3000, true) }
        assertEquals(1f, share)
        // Ready early: nothing stops it.
        assertEquals(0.5f, StartupStyle.advance(0.4f, 300f, 3000, true), 0.001f)
    }

    @Test
    fun `asking reaches every choice`() {
        assertEquals(StartupStyle.entries.map { it.id }, AppSettingRoute.PHONE_KEYS["startup_animation"])
        assertEquals(StartupColour.entries.map { it.id }, AppSettingRoute.PHONE_KEYS["startup_colour"])
        assertEquals(
            StartupStyle.SPEED_STEPS.map { StartupStyle.speedId(it) } + listOf("faster", "slower", "default"),
            AppSettingRoute.PHONE_KEYS["startup_speed"],
        )
    }

    /** Loading does not wait for it: the runtime starts first, and the drawing asks it for nothing. */
    @Test
    fun `nothing waits for the animation`() {
        val main = File("src/main/java/com/jarvis/client/MainActivity.kt").readText()
        val start = main.indexOf("JarvisRuntime.initialize(this)")
        val show = main.indexOf("setContent { App() }")
        assert(start in 0 until show)
        assert("JarvisRuntime" !in File("src/main/java/com/jarvis/client/ui/StartupAnimation.kt").readText())
    }
}
