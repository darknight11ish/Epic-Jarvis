package com.jarvis.client

import com.jarvis.client.ui.OpenPlace
import com.jarvis.client.ui.PrivacyPage
import com.jarvis.client.ui.Screen
import com.jarvis.client.ui.screens.BrainSections
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** The phone's Privacy page (2026-12-30): every row lands somewhere real. */
class PrivacyPageTest {

    private fun source(name: String): String =
        File("src/main/java/com/jarvis/client/$name").readText()

    private val rows = PrivacyPage.CARDS.flatMap { it.rows }

    @Test
    fun `four cards in the approved order, with no repeated row`() {
        assertEquals(
            listOf(
                "What can leave your PC", "What Atlas remembers",
                "What Atlas may do", "Locks and your copies",
            ),
            PrivacyPage.CARDS.map { it.title },
        )
        assertEquals(rows.size, rows.map { it.id }.toSet().size)
    }

    @Test
    fun `every row lands on a row that exists`() {
        val settings = source("ui/screens/SettingsScreen.kt")
        for (row in rows) {
            val section = row.section
            when (row.screen) {
                Screen.SETTINGS ->
                    assertTrue(row.id, settings.contains("item(key = \"$section\")"))
                Screen.BRAIN -> assertNotNull(row.id, BrainSections.sectionOf(section!!))
                Screen.HISTORY ->
                    assertTrue(row.id, source("ui/screens/HistoryScreen.kt").contains("item(key = \"$section\")"))
                Screen.SECURITY -> Unit
                else -> throw AssertionError("${row.id}: unexpected screen ${row.screen}")
            }
        }
    }

    @Test
    fun `chat history lands on the history switch`() {
        val row = rows.first { it.id == "history" }
        assertEquals(Screen.HISTORY, row.screen)
        assertEquals("settings", row.section)
        val screen = source("ui/screens/HistoryScreen.kt")
        assertTrue("HistoryScreen does not scroll to the section it is given",
            screen.contains("ScrollToKeyOnce(mainList, initialSection"))
        assertTrue("the switch stays folded away",
            screen.contains("if (initialSection == \"settings\") settingsOpen = true"))
        assertTrue("MainActivity does not pass the section to History",
            source("MainActivity.kt").contains("initialSection = sectionFor(Screen.HISTORY)"))
    }

    @Test
    fun `open the privacy page opens this screen`() {
        assertEquals("privacy", PrivacyPage.openFromRoute("{\"open_brain\":\"privacy\"}"))
        assertEquals(null, PrivacyPage.openFromRoute("{\"open_brain\":\"history\"}"))
        assertEquals(OpenPlace.Where.Go(Screen.PRIVACY, null), OpenPlace.whereFor("privacy"))
        assertEquals(OpenPlace.Where.Go(Screen.HELP, null), OpenPlace.whereFor("help"))
        assertEquals(OpenPlace.Where.Go(Screen.FAQ, null), OpenPlace.whereFor("faq"))
    }

    @Test
    fun `a state that was not read says Open`() {
        assertEquals("Open", PrivacyPage.switchWord(null))
        assertEquals("Open", PrivacyPage.historyWord(null, null))
        assertEquals("On", PrivacyPage.switchWord(true))
        assertEquals("Not kept", PrivacyPage.historyWord(false, true))
        assertEquals("Kept, encrypted", PrivacyPage.historyWord(true, true))
    }

    @Test
    fun `the page says it gathers the main controls, not every record`() {
        assertTrue("the subtitle still claims everything Atlas keeps",
            !PrivacyPage.SUBTITLE.contains("What Atlas keeps", ignoreCase = true))
        assertTrue("the subtitle does not name the main controls",
            PrivacyPage.SUBTITLE.contains("main privacy controls", ignoreCase = true))
        assertTrue("the note does not say it is not a complete list",
            PrivacyPage.NOTE.contains("not a complete list of every record Atlas keeps on your PC"))
        assertTrue("the note does not say other records are not shown",
            PrivacyPage.NOTE.contains("other records Atlas writes by itself are not shown here"))
        assertTrue("the note no longer says nothing is changed",
            PrivacyPage.NOTE.contains("Nothing is changed on this page"))
    }
}
