package com.jarvis.client

import com.jarvis.client.ui.LimitsGroups
import com.jarvis.client.ui.SettingsJump
import com.jarvis.client.ui.SettingsSearch
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Atlas Live's own section in Settings (2026-12-14, the owner's answer "2b":
 * "Atlas Live gets its own section in Settings"). It is the Limits card drawn
 * for the PC's `live_*` rows only, and the Limits card leaves those rows out,
 * so every Live setting has exactly ONE home on the phone.
 */
class LiveSettingsSectionTest {

    private val plate = SourceFile.read(
        "jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/LimitsPlate.kt",
    )
    private val screen = SourceFile.read(
        "jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/SettingsScreen.kt",
    )

    @Test
    fun `only the live rows are Atlas Live's`() {
        for (k in listOf(
            "live_idle_seconds", "live_hold_words", "live_hold_seconds",
            "live_think_hold_seconds", "live_say_failures", "live_finish_pause_ms",
        )) assertTrue(k, LimitsGroups.isLive(k))
        for (k in listOf("undo_window", "standby_hours_on", "voice_bar", "a_row_from_a_newer_pc")) {
            assertFalse(k, LimitsGroups.isLive(k))
        }
    }

    @Test
    fun `the section sits under Talking and learning, right after Hands-free`() {
        val rows = SettingsJump.TALKING.rows
        assertEquals(rows.indexOf("handsfree") + 1, rows.indexOf("live"))
        assertEquals(SettingsJump.TALKING, SettingsJump.groupOf("live"))
        assertTrue(SettingsJump.ENTRIES.any { it.key == "live" && it.label == "Atlas Live" })
        assertNotNull("the search box can find it", SettingsSearch.row("live"))
    }

    @Test
    fun `the screen draws the Limits card for the live rows, and the card leaves them out`() {
        assertTrue(screen.contains("if (drawn(\"live\")) item(key = \"live\") {"))
        assertTrue(screen.contains("LimitsSection(canAct = canAct, liveOnly = true)"))
        assertTrue(
            "one home per setting: each half takes the rows the other leaves",
            plate.contains(
                "rows = if (liveOnly) kept.filter { isLive(it.key) } else kept.filterNot { isLive(it.key) }",
            ),
        )
        assertTrue("the Limits card says where the rows went", plate.contains("if (liveMoved) {"))
    }
}
