package com.jarvis.client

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
    fun `a state that was not read says Open`() {
        assertEquals("Open", PrivacyPage.switchWord(null))
        assertEquals("Open", PrivacyPage.historyWord(null, null))
        assertEquals("On", PrivacyPage.switchWord(true))
        assertEquals("Not kept", PrivacyPage.historyWord(false, true))
        assertEquals("Kept, encrypted", PrivacyPage.historyWord(true, true))
    }
}
