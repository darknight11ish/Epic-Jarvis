package com.jarvis.client

import com.jarvis.client.ui.LimitsGroups
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The Limits card's small headings (2026-12-14, the owner's "review and
 * streamline the phone app UI and add greater flexibility"). See
 * [LimitsGroups]: grouping is by key, the PC is unchanged, and no row is ever
 * dropped.
 */
class LimitsGroupsTest {

    /** The PC's real table on main that day, in its own order. */
    private val pcOrder = listOf(
        "standby_hours_on", "standby_hours_unload", "standby_hours_start", "standby_hours_end",
        "undo_window", "approval_wait", "live_idle_seconds", "live_hold_words",
        "live_hold_seconds", "live_think_hold_seconds", "live_say_failures",
        "live_finish_pause_ms", "voice_on_graphics_card", "jobs_per_tick",
        "watch_star_jump", "watch_star_floor", "study_run_cards", "tag_suggest_age",
        "memory_people", "voice_bar", "trusted_actions",
    )

    @Test
    fun `Atlas Live comes first and holds every live row in the PC's order`() {
        val groups = LimitsGroups.group(pcOrder) { it }
        assertEquals(LimitsGroups.LIVE, groups.first().first)
        assertEquals(
            listOf("live_idle_seconds", "live_hold_words", "live_hold_seconds",
                "live_think_hold_seconds", "live_say_failures", "live_finish_pause_ms"),
            groups.first().second,
        )
    }

    @Test
    fun `every row is drawn exactly once and nothing lands in Other today`() {
        val groups = LimitsGroups.group(pcOrder) { it }
        assertEquals(pcOrder.sorted(), groups.flatMap { it.second }.sorted())
        assertTrue("a known row fell into Other", groups.none { it.first == LimitsGroups.OTHER })
        assertEquals(
            listOf(LimitsGroups.LIVE, LimitsGroups.APPROVALS, LimitsGroups.QUIET, LimitsGroups.VOICE,
                LimitsGroups.BACKGROUND, LimitsGroups.MEMORY),
            groups.map { it.first },
        )
    }

    @Test
    fun `a newer PC's rows still show - live ones under Atlas Live, the rest under Other`() {
        val groups = LimitsGroups.group(listOf("brand_new_row", "live_start_words", "undo_window")) { it }
        assertEquals(
            listOf(
                LimitsGroups.LIVE to listOf("live_start_words"),
                LimitsGroups.APPROVALS to listOf("undo_window"),
                LimitsGroups.OTHER to listOf("brand_new_row"),
            ),
            groups,
        )
    }

    @Test
    fun `the chat history, memory total and full tool list rows go under Memory`() {
        val keys = listOf("chat_history_exchanges", "memory_total_chars", "tools_full_list_fallback")
        keys.forEach { assertEquals(it, LimitsGroups.MEMORY, LimitsGroups.headingFor(it)) }
        val groups = LimitsGroups.group(pcOrder + keys) { it }
        assertTrue("a known row fell into Other", groups.none { it.first == LimitsGroups.OTHER })
        assertEquals(
            listOf("study_run_cards", "tag_suggest_age", "memory_people") + keys,
            groups.first { it.first == LimitsGroups.MEMORY }.second,
        )
    }

    @Test
    fun `Live's four main rows come first in their order, everything else is Advanced`() {
        val live = listOf(
            "live_idle_seconds", "live_hold_words", "live_hold_seconds", "live_speed",
            "live_wake_alone_starts", "live_a_newer_row",
        )
        val (main, extra) = LimitsGroups.splitLive(live) { it }
        assertEquals(
            listOf("live_speed", "live_idle_seconds", "live_wake_alone_starts", "live_hold_words"),
            main,
        )
        assertEquals(listOf("live_hold_seconds", "live_a_newer_row"), extra)
    }

    @Test
    fun `no rows, no headings`() {
        assertEquals(emptyList<Pair<String, List<String>>>(), LimitsGroups.group(emptyList<String>()) { it })
    }

    @Test
    fun `the card draws the groups and still draws every row with LimitRow`() {
        val plate = SourceFile.read(
            "jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/LimitsPlate.kt",
        )
        assertTrue(plate.contains("LimitsGroups.group(v) { it.key }"))
        assertTrue(plate.contains("splitLive(inGroup) { it.key }"))
        assertTrue(plate.contains("main.forEach { draw(it) }"))
        assertTrue(plate.contains("extra.forEach { draw(it) }"))
    }
}
