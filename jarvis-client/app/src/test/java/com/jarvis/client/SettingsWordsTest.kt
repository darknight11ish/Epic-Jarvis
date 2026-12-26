package com.jarvis.client

import com.jarvis.client.ui.SettingsSearch
import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.File

/**
 * The words a person types in Settings search (the owner, 2026-12-25: "hey
 * Atlas" answered "Nothing here matches"). The list is shared with the desktop:
 * `jarvis-desktop/tests/fixtures/settings-words-cases.json`.
 */
class SettingsWordsTest {

    private fun repo(rel: String): File =
        generateSequence(File("").absoluteFile) { it.parentFile }
            .map { File(it, rel) }
            .first { it.exists() }

    /** (query, section key) for every case that names a phone section. */
    private val cases: List<Pair<String, String>> by lazy {
        val file = repo("jarvis-desktop/tests/fixtures/settings-words-cases.json")
        // One case per line in the fixture, so no JSON library is needed.
        file.readLines().mapNotNull { line ->
            val q = Regex("\"q\": \"([^\"]+)\"").find(line)?.groupValues?.get(1)
            val phone = Regex("\"phone\": \"([^\"]+)\"").find(line)?.groupValues?.get(1)
            if (q != null && phone != null) q to phone else null
        }
    }

    @Test
    fun `the words a person types find the section`() {
        val missed = cases
            .filter { (q, key) -> key !in SettingsSearch.matching(q) }
            .map { (q, key) -> "\"$q\" does not show $key (got ${SettingsSearch.matching(q)})" }
        assertEquals(emptyList<String>(), missed)
    }

    /** A new Settings section cannot ship without words to find it by. */
    @Test
    fun `every section has search words in the shared list`() {
        val bare = SettingsSearch.SECTION_KEYS - cases.map { it.second }.toSet()
        assertEquals(
            "add a case with a word a person would type to settings-words-cases.json",
            emptySet<String>(),
            bare,
        )
    }

    /** Every setting the PC's own limits table sends this phone is findable by its title. */
    @Test
    fun `every PC limit row is found by its own title`() {
        val src = repo("backend/jarvis_limits.py").readText()
        // Limit("key", "section", "name", "Title", ... app="desktop" rows are not the phone's.
        val starts = Regex("""Limit\(\s*"(\w+)",\s*"[\w.]*",\s*"\w*",\s*"((?:[^"\\]|\\.)*)"""")
            .findAll(src).toList()
        assertEquals("the reader must see the table", true, starts.size > 30)
        val missed = starts.mapIndexedNotNull { i, m ->
            val end = starts.getOrNull(i + 1)?.range?.first ?: src.length
            if (src.substring(m.range.first, end).contains("app=\"desktop\"")) return@mapIndexedNotNull null
            val key = m.groupValues[1]
            val title = m.groupValues[2].replace("\\\"", "\"").removeSuffix(" (on your PC)")
            val section = when {
                key.startsWith("live_") -> "live"
                key.startsWith("notif_") -> "jarvis-notify"
                else -> "limits"
            }
            if (section in SettingsSearch.matching(title)) null else "$section misses \"$title\""
        }
        assertEquals(emptyList<String>(), missed)
    }

    /** Things this phone keeps outside Settings say where they are. */
    @Test
    fun `things kept elsewhere say where they are`() {
        for ((query, id) in listOf(
            "gpu" to "settings.hardware",
            "graphics card" to "settings.second-card",
            "big model" to "settings.big-model",
            "change model" to "brain.model.models",
            "morning briefing" to "brain.work.briefing",
            "money" to "settings.spending",
            "saved facts" to "brain.memory.auto",
            "chat history" to "entry.history",
        )) {
            val found = SettingsSearch.elsewhereMatching(query).map { it.menuId }
            assertEquals("\"$query\": $found", true, id in found)
        }
    }
}
