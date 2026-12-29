package com.jarvis.client

import com.jarvis.client.data.Look
import com.jarvis.client.net.AppSettingRoute
import com.jarvis.client.ui.screens.SimpleHome
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Simple Home (2026-12-26, the owner's "Tidy plus Simple Home"): off by
 * default, changeable by chat and Live, and it hides dressing but never a
 * safety control.
 */
class SimpleHomeTest {

    @Test
    fun `off by default and reachable by chat`() {
        assertFalse(Look().simpleHome)
        assertEquals(listOf("on", "off"), AppSettingRoute.PHONE_KEYS.getValue("simple_home"))
    }

    @Test
    fun `lean covers chat only and simple home`() {
        assertFalse(SimpleHome.lean(chatOnly = false, simpleHome = false))
        assertTrue(SimpleHome.lean(chatOnly = true, simpleHome = false))
        assertTrue(SimpleHome.lean(chatOnly = false, simpleHome = true))
    }

    @Test
    fun `the tabs row folds behind the status line on simple home`() {
        assertTrue(SimpleHome.navPinned(navAlwaysShown = true, shortScreen = false, simpleHome = false))
        assertFalse(SimpleHome.navPinned(navAlwaysShown = true, shortScreen = false, simpleHome = true))
        assertFalse(SimpleHome.navPinned(navAlwaysShown = true, shortScreen = true, simpleHome = false))
    }

    @Test
    fun `the choice is saved and read back`() {
        val store = source("jarvis-client/app/src/main/java/com/jarvis/client/data/AppearanceStore.kt")
        assertTrue(store.contains("put(\"simple_home\", l.simpleHome)"))
        assertTrue(store.contains("simpleHome = b(\"simple_home\", d.simpleHome)"))
    }

    @Test
    fun `home hides dressing but keeps every safety control`() {
        val home = source("jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/HomeScreen.kt")
        // The row of safety chips (Stop, Approvals) stays on Simple Home; only
        // its Cards button moves into More.
        assertTrue(home.contains("showCards = !state.simpleHome,"))
        val bar = home.substringAfter("private fun HomeBar(").take(1200)
        assertTrue(bar.contains("val hasCards = showCards &&"))
        assertTrue("the safety chips are drawn whatever showCards says",
            bar.contains("val safety = HudLayout.homeStrip(layout, menus)"))
        val barCall = home.substringBefore("                HomeBar(\n").takeLast(400)
        assertTrue("the bar is hidden by Chat only alone", barCall.contains("if (!chatOnly) {"))
        // Lockdown, trusted and approvals-off lines stay: HomeStatus keeps them when lean.
        assertTrue(home.contains("HomeStatusBlock(state, actions, lean, keyboardUp = imeVisible)"))
        // Live's on-air sign stays on Simple Home.
        assertTrue(home.contains("if (!chatOnly) HomeLiveStrip(onOpen = actions.onOpenLive)"))
        // The face is kept: its test reads chatOnly, never lean.
        assertTrue(home.contains("if (state.faceSize.hidden || chatOnly || shortScreen) {"))
        // The cards and the way back are in More while it is on.
        val more = home.substringAfter("if (state.simpleHome) {").take(500)
        assertTrue(more.contains("onOpenCards()"))
        assertTrue(more.contains("actions.onSetSimpleHome(false)"))
    }

    @Test
    fun `chat and live change it through the same save`() {
        val main = source("jarvis-client/app/src/main/java/com/jarvis/client/MainActivity.kt")
        val branch = main.substringAfter("\"simple_home\" -> {").take(300)
        assertTrue(branch.contains("nowLook.copy(simpleHome = on)"))
        assertTrue(main.contains("simpleHome = look.simpleHome,"))
    }

    private fun source(rel: String): String {
        var d: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (d != null) {
            val f = File(d, rel)
            if (f.isFile) return f.readText().lines()
                .filterNot { it.trimStart().startsWith("//") }.joinToString("\n")
            d = d.parentFile
        }
        error("not found: $rel")
    }
}
