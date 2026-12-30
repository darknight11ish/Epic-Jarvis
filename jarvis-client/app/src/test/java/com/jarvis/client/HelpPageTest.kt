package com.jarvis.client

import com.jarvis.client.net.Features
import com.jarvis.client.ui.HelpPage
import com.jarvis.client.ui.Reach
import com.jarvis.client.ui.reach
import com.jarvis.client.ui.Screen
import com.jarvis.client.ui.screens.BrainSections
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** The phone's Help screen (2026-12-30). */
class HelpPageTest {

    private val asset = File("src/main/assets")

    @Test
    fun `four tabs in the approved order`() {
        assertEquals(
            listOf("Start here", "Everything Atlas can do", "Tutorials and the FAQ", "Rules"),
            HelpPage.Tab.entries.map { it.label },
        )
    }

    @Test
    fun `every row lands somewhere real`() {
        val settings = File("src/main/java/com/jarvis/client/ui/screens/SettingsScreen.kt").readText()
        for (row in HelpPage.CARDS.flatMap { it.rows }) {
            when (row.screen) {
                null -> assertTrue(row.id, row.tab != null || row.id == HelpPage.CONNECTED_ID)
                Screen.SETTINGS -> assertTrue(row.id, settings.contains("\"${row.section}\""))
                Screen.BRAIN -> assertNotNull(row.id, BrainSections.sectionOf(row.section!!))
                else -> assertEquals(Screen.CHECKS, row.screen)
            }
        }
    }

    @Test
    fun `with no PC no row leads to a screen that needs one`() {
        val rows = HelpPage.cards(paired = false).flatMap { it.rows }
        assertTrue(rows.none { it.screen?.reach() == Reach.NEEDS_PC })
        assertTrue(rows.any { it.id == "set-up" })
        assertEquals(HelpPage.CARDS, HelpPage.cards(paired = true))
    }

    @Test
    fun `search needs every word`() {
        val all = Features.readOf(File(asset, Features.ASSET).readText())
        assertEquals(all.size, HelpPage.matching(all, "  ").size)
        assertTrue(HelpPage.matching(all, "zzzz-nothing").isEmpty())
        val one = all.first()
        assertTrue(HelpPage.matching(all, one.title).contains(one))
    }

    @Test
    fun `the rules file ships and reads`() {
        val groups = HelpPage.readRules(File(asset, HelpPage.RULES_ASSET).readText())
        assertTrue(groups.size >= 3)
        assertTrue(groups.all { g -> g.rules.isNotEmpty() && g.rules.all { it.title.isNotBlank() && it.what.isNotBlank() } })
    }

    @Test
    fun `it is the newest screen`() {
        // Screens are only ever added at the end (the back stack is saved as names).
        assertEquals(Screen.HELP, Screen.entries.last())
    }
}
