package com.jarvis.client

import com.jarvis.client.ui.NavTabs
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * "Buttons on the tabs row" (2026-12-14, the owner's "review and streamline
 * the phone app UI and add greater flexibility"). See [NavTabs]. The pure
 * rules first, then the wiring, read from the sources in the app's usual way
 * (`HomeNavRowTest`): a JVM test cannot draw Compose.
 */
class NavTabsTest {

    @Test
    fun `nothing saved means the usual six in the usual order`() {
        assertEquals(
            listOf("brain", "jobs", "live", "reminders", "settings", "help"),
            NavTabs.parse(null),
        )
        assertEquals(NavTabs.DEFAULT, NavTabs.parse(NavTabs.encode(NavTabs.DEFAULT)))
    }

    @Test
    fun `a saved line is read forgivingly`() {
        // Unknown ids dropped, repeats counted once, Settings put back.
        assertEquals(listOf("live", "brain", "settings"), NavTabs.parse("live, brain,unknown,live"))
        // An empty line still leaves the way back to Appearance.
        assertEquals(listOf("settings"), NavTabs.parse(""))
    }

    @Test
    fun `Settings can be moved but never hidden`() {
        assertEquals(NavTabs.DEFAULT, NavTabs.toggle(NavTabs.DEFAULT, NavTabs.SETTINGS))
        val moved = NavTabs.move(NavTabs.DEFAULT, NavTabs.SETTINGS, earlier = true)
        assertEquals(listOf("brain", "jobs", "live", "settings", "reminders", "help"), moved)
    }

    @Test
    fun `hiding and showing a tab`() {
        val noHelp = NavTabs.toggle(NavTabs.DEFAULT, NavTabs.HELP)
        assertFalse(NavTabs.HELP in noHelp)
        assertEquals(listOf(NavTabs.HELP), NavTabs.hidden(noHelp))
        // Shown again, it goes at the end of the row.
        val back = NavTabs.toggle(NavTabs.toggle(NavTabs.DEFAULT, NavTabs.BRAIN), NavTabs.BRAIN)
        assertEquals(listOf("jobs", "live", "reminders", "settings", "help", "brain"), back)
    }

    @Test
    fun `moving past an end changes nothing`() {
        assertEquals(NavTabs.DEFAULT, NavTabs.move(NavTabs.DEFAULT, NavTabs.BRAIN, earlier = true))
        assertEquals(NavTabs.DEFAULT, NavTabs.move(NavTabs.DEFAULT, NavTabs.HELP, earlier = false))
        assertEquals(NavTabs.DEFAULT, NavTabs.move(NavTabs.DEFAULT, "nope", earlier = false))
    }

    @Test
    fun `the picker's buttons say what they do to TalkBack`() {
        assertEquals("Move Live left", NavTabs.leftWords(NavTabs.LIVE))
        assertEquals("Hide Jobs from the row", NavTabs.hideWords(NavTabs.JOBS))
        assertEquals("Show Help on the row", NavTabs.showWords(NavTabs.HELP))
        for (id in NavTabs.DEFAULT) assertFalse(NavTabs.label(id).contains("Jarvis"))
    }

    @Test
    fun `Home's row follows the saved tabs and Appearance offers the picker`() {
        val home = SourceFile.read("jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/HomeScreen.kt")
        val row = home.substringAfter("private fun NavRow(").substringBefore("\n@Composable")
        assertTrue(row.contains("NavTabsStore.tabs.collectAsState()"))
        assertTrue(row.contains("for (tab in tabs)"))
        val appearance = SourceFile.read(
            "jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/AppearanceScreen.kt",
        )
        assertTrue(appearance.contains("NavTabsSetting()"))
    }

    @Test
    fun `Live's top bar opens Settings at Atlas Live's own section`() {
        val live = SourceFile.read("jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/LiveScreen.kt")
        assertTrue(live.contains("trailing = { Quiet(LIVE_SETTINGS, onClick = onOpenLiveSettings) }"))
        val activity = SourceFile.read("jarvis-client/app/src/main/java/com/jarvis/client/MainActivity.kt")
        val wire = activity.substringAfter("onOpenLiveSettings = {").substringBefore("},")
        assertTrue(wire.contains("pendingSection = \"live\""))
        assertTrue(wire.contains("nav.go(Screen.SETTINGS)"))
    }
}
