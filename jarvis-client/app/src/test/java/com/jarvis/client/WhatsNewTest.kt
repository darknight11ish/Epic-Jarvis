package com.jarvis.client

import com.jarvis.client.net.ApiError
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.WhatsNew
import java.io.File
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * "What's new in Atlas" on the phone (2026-12-12): the reading of
 * `GET /api/recent-changes` (docs/JARVIS-API.md section 206). The shapes are
 * the three honest answers backend/jarvis_brain_reads.py `_recent_changes_answer`
 * gives, written out by hand because the READING is what is checked.
 */
class WhatsNewTest {

    private fun json(text: String): JsonObject =
        JarvisJson.parseToJsonElement(text).jsonObject

    @Test
    fun the_pcs_bullets_are_shown_in_its_own_order_with_its_version() {
        val shown = WhatsNew.parse(
            json(
                """{"ok": true, "available": true, "version": "1.4.2",
                   "bullets": ["Newest change.", "  ", "Older change."],
                   "empty_words": "Nothing recorded.", "source": "x"}""",
            ),
        )
        assertEquals("This PC runs Atlas 1.4.2.", shown.versionLine)
        assertEquals(listOf("Newest change.", "Older change."), shown.bullets)
        assertEquals("", shown.words)
    }

    @Test
    fun an_empty_record_says_the_pcs_own_sentence_never_an_invented_one() {
        val shown = WhatsNew.parse(
            json("""{"ok": true, "available": true, "version": "", "bullets": [], "empty_words": "Nothing recorded."}"""),
        )
        assertTrue(shown.bullets.isEmpty())
        assertEquals("", shown.versionLine)
        assertEquals("Nothing recorded.", shown.words)
        val bare = WhatsNew.parse(json("""{"ok": true, "available": true, "bullets": []}"""))
        assertEquals(WhatsNew.EMPTY, bare.words)
    }

    @Test
    fun the_dated_log_is_read_marked_and_filtered() {
        val shown = WhatsNew.parse(
            json(
                """{"ok": true, "available": true, "bullets": ["x"], "days": [
                   {"date": "2026-12-22", "items": [
                     {"kind": "atlas", "title": "A change", "detail": "d"},
                     {"kind": "yours", "title": "Added the skill", "detail": "e"},
                     {"kind": "atlas", "title": " "}]}]}""",
            ),
        )
        assertEquals(2, shown.days.single().entries.size)
        val mine = WhatsNew.filtered(shown.days, WhatsNew.Filter.YOURS)
        assertEquals("Added the skill", mine.single().entries.single().title)
        assertTrue(mine.single().entries.single().yours)
        assertEquals(
            "Tell me about the change log entry \"A change\" (2026-12-22).",
            WhatsNew.question("A change", "2026-12-22"),
        )
    }

    @Test
    fun a_pc_without_the_record_is_not_shown_as_no_changes() {
        val shown = WhatsNew.parse(
            json("""{"ok": false, "available": false, "why": "Run apply-patches.", "bullets": []}"""),
        )
        assertTrue(shown.bullets.isEmpty())
        assertEquals("Run apply-patches.", shown.words)
        assertEquals(WhatsNew.UNAVAILABLE, WhatsNew.failed(ApiError.NotFound).words)
        assertEquals(WhatsNew.UNAVAILABLE, WhatsNew.failed(ApiError.Server(501, "")).words)
        assertEquals(WhatsNew.NOT_NOW, WhatsNew.failed(ApiError.Unreachable("down")).words)
    }

    @Test
    fun never_more_than_the_pc_sends() {
        val many = (1..40).joinToString(",") { "\"Change $it.\"" }
        val shown = WhatsNew.parse(json("""{"available": true, "bullets": [$many]}"""))
        assertEquals(WhatsNew.MAX_BULLETS, shown.bullets.size)
    }

    @Test
    fun the_words_say_atlas_and_the_screen_reads_this_route() {
        assertFalse(WhatsNew.HEADING.contains("Jarvis"))
        assertFalse(WhatsNew.VERSION_LEAD.contains("Jarvis"))
        assertEquals("/api/recent-changes", WhatsNew.PATH)
        val plate = File("src/main/java/com/jarvis/client/ui/screens/TutorialsPlate.kt").readText()
        assertTrue(plate.contains("WhatsNewList()"))
        assertTrue(plate.contains("JarvisRuntime.whatsNew()"))
    }

    private fun entry(title: String, fix: Boolean = false, yours: Boolean = false) =
        WhatsNew.Entry(title, "", yours, fix)

    private val log = listOf(
        WhatsNew.Day("2026-12-27", listOf(entry("A fix", fix = true), entry("A feature"))),
        WhatsNew.Day("2026-12-26", listOf(entry("weather", yours = true), entry("Older"))),
    )

    @Test
    fun the_pop_up_shows_only_what_was_not_shown_before() {
        assertEquals(listOf("A fix", "A feature", "Older"), WhatsNew.unseen(log, null).map { it.title })
        assertEquals(listOf("A fix"), WhatsNew.unseen(log, setOf("A feature", "Older")).map { it.title })
        assertTrue(WhatsNew.unseen(log, WhatsNew.remember(log, null)).isEmpty())
    }

    @Test
    fun the_pop_up_lists_features_first_and_fixes_below() {
        val both = WhatsNew.lists(WhatsNew.unseen(log, null))
        assertEquals(listOf(WhatsNew.POPUP_FEATURES, WhatsNew.POPUP_FIXES), both.map { it.first })
        assertEquals(
            listOf(WhatsNew.POPUP_FIXES),
            WhatsNew.lists(listOf(entry("x", fix = true))).map { it.first },
        )
    }

    @Test
    fun a_fix_is_read_from_the_pcs_answer() {
        val shown = WhatsNew.parse(
            json(
                """{"ok": true, "available": true, "bullets": ["x"], "days": [
                   {"date": "", "items": [
                     {"kind": "atlas", "title": "Repaired", "detail": "", "fix": true},
                     {"kind": "atlas", "title": "New", "detail": ""}]}]}""",
            ),
        )
        assertEquals(listOf(true, false), shown.days.single().entries.map { it.fix })
    }
}
