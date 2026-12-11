package com.jarvis.client

import com.jarvis.client.ui.OpenPlace
import com.jarvis.client.ui.Screen
import com.jarvis.client.ui.screens.PlateList
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * [OpenPlace]: where "open <a settings section>" goes on the phone (phone
 * walk-through, 2026-09-27 - "open help" and friends used to land at the
 * top of Settings, which has none of them).
 */
class OpenPlaceTest {

    @Test
    fun `the places the walk-through named go to their own screens`() {
        assertEquals(OpenPlace.Where.Go(Screen.FAQ, null), OpenPlace.whereFor("faq"))
        assertEquals(OpenPlace.Where.Go(Screen.FAQ, "about"), OpenPlace.whereFor("about"))
        assertEquals(OpenPlace.Where.Go(Screen.CHECKS, "connection"), OpenPlace.whereFor("connection"))
        // The phone's own Brain plates (BrainScreen.kt). "spending" belongs in
        // this list and was missing from it - it sat in OpenPlace.PC_ONLY, so
        // "open spending" on the phone answered "only in Jarvis on your PC"
        // although the phone draws the Spending plate (`item(key =
        // "spending")`, menu "settings.spending", available on the phone in
        // contract/menu-cases.json). Adding it here is what would have caught
        // that (2026-10-08).
        for ((id, key) in listOf(
            "briefing-settings" to "briefing",
            "spending" to "spending",
            // The Galaxy (2026-10-11): the phone's Galaxy is the Brain's
            // "people-and-things" plate, so "open the galaxy" goes there
            // instead of answering "only in Jarvis on your PC". The plate
            // carries the hidden-lists guard itself.
            "galaxy" to "people-and-things",
            "brain.tab.galaxy" to "people-and-things",
            // "open my projects" / "show the Atlas project" (2026-12-11): the PC
            // now sends open_place "projects" for it.
            "projects" to "projects",
        )) {
            assertEquals(id, OpenPlace.Where.Go(Screen.BRAIN, key), OpenPlace.whereFor(id))
        }
        assertEquals(OpenPlace.Where.Go(Screen.VOICES, null), OpenPlace.whereFor("voices"))
    }

    @Test
    fun `Settings rows still go to Settings, by the same id`() {
        for (id in listOf("voice", "security", "manner", "web-search", "backup", "watch-notify", "devices", "quick-tiles")) {
            assertEquals(id, OpenPlace.Where.Go(Screen.SETTINGS, id), OpenPlace.whereFor(id))
        }
    }

    @Test
    fun `a place only the PC has says so instead of opening a screen`() {
        // "media-index" (F5 S2/S3, 2026-10-20): the searchable-recordings
        // index is a PC-side store whose Settings card, switch and Delete are
        // the desktop's; S3 keeps that one-sided on purpose, and this line pins
        // the honest sentence rather than adding a phone control that cannot
        // work.
        for (id in listOf("shortcuts", "account-secrets", "tool-updates", "more-options",
                          "start-jarvis", "crash-notes", "media-index")) {
            assertEquals(id, OpenPlace.Where.OnPc(OpenPlace.ON_PC), OpenPlace.whereFor(id))
        }
        assertTrue(OpenPlace.ON_PC.contains("your PC"))
    }

    @Test
    fun `an id newer than this app still just opens Settings`() {
        assertEquals(OpenPlace.Where.Go(Screen.SETTINGS, "something-new"), OpenPlace.whereFor("something-new"))
    }

    /**
     * Every section the backend can name (jarvis_settings_registry.py's
     * `SECTIONS`, read as text) has a decision here - so one added there
     * without a phone decision fails this test rather than quietly landing
     * at the top of Settings again.
     */
    @Test
    fun `every section in the registry has a phone decision`() {
        val py = repoFile("backend/jarvis_settings_registry.py").readText()
        val block = py.substringAfter("SECTIONS: tuple = (").substringBefore("\n)\n")
        val ids = Regex("Section\\(\"([\\w-]+)\"").findAll(block).map { it.groupValues[1] }.toList()
        assertTrue("no Section(...) ids found - did this test's own extraction break?", ids.size > 10)
        val missing = ids.filter { it !in OpenPlace.KNOWN }
        assertTrue("no phone decision in OpenPlace.kt for: $missing", missing.isEmpty())
    }

    /** Every Settings target is a key SettingsScreen.kt can actually scroll to. */
    @Test
    fun `every Settings target is in SettingsScreen's own index map`() {
        val kt = repoFile("jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/SettingsScreen.kt").readText()
        val map = kt.substringAfter("SETTINGS_ITEM_INDEX: Map<String, Int> = mapOf(").substringBefore("\n)")
        val keys = Regex("\"([\\w-]+)\" to \\d+").findAll(map).map { it.groupValues[1] }.toSet()
        assertTrue("SETTINGS_ITEM_INDEX not found", keys.isNotEmpty())
        for (id in OpenPlace.KNOWN) {
            val where = OpenPlace.whereFor(id)
            if (where is OpenPlace.Where.Go && where.screen == Screen.SETTINGS) {
                // A screen-level place ("settings" itself) opens at the top;
                // any id with a row must name a row that exists.
                val section = where.section ?: continue
                assertTrue("$id goes to Settings, which has no row keyed $section", section in keys)
            }
        }
    }

    /** Every Brain, Help and Checks target is a real `item(key = ...)` on that screen. */
    @Test
    fun `every other target is a real item key on its screen`() {
        val dir = "jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/"
        val files = mapOf(
            Screen.BRAIN to "BrainScreen.kt",
            Screen.FAQ to "FaqScreen.kt",
            Screen.CHECKS to "ReadinessScreen.kt",
        )
        for (id in OpenPlace.KNOWN) {
            val where = OpenPlace.whereFor(id) as? OpenPlace.Where.Go ?: continue
            val section = where.section ?: continue
            val file = files[where.screen] ?: continue
            val src = repoFile(dir + file).readText()
            assertTrue("$id: $file draws no plate/item named \"$section\"", src.draws(section))
        }
    }

    /**
     * Does this screen draw the plate/item named [name]?
     *
     * Brain's plates go through `plate("...")` since 2026-10-10 (BrainSections.kt):
     * one recorder writes their item keys, `brain-plate:<name>`, which is what
     * keeps a plate's key from ever equalling its heading's. The screen's own line
     * names the plate, and the other screens still spell out `item(key = "...")`.
     *
     * A Brain plate's key is looked up by equality elsewhere (the screen's own
     * `plateKeyAt`), so this also accepts the literal `item(key = "brain-plate:...")`
     * spelling, which is what `BrainListTest` pins.
     *
     * F6 (2026-11-03): two plates - Memory and Wiki - are drawn through the
     * "is this plate drawn at all" guard, `plate(if (plateDrawn("memory"))
     * "memory" else "memory-hidden")`, so the literal `plate("memory")` form
     * never appears for them. Their key is still exactly "memory"/"wiki" (the
     * recorder takes the if-expression's value), which is why the fourth
     * spelling is accepted here rather than renaming the plates.
     */
    private fun String.draws(name: String): Boolean =
        plateDrawnUnder(name) ||
            contains("item(key = \"$name\")") ||
            contains("item(key = \"${PlateList.PLATE_PREFIX}$name\")") ||
            contains("plate(if (plateDrawn(\"$name\"))")

    /**
     * Whether some `plate("...")` call here names [name] - with or without the
     * `drawn = ...` argument a plate that guards ITSELF passes (2026-10-11:
     * `people-and-things` asks to be drawn whatever the private-lists rule says,
     * because it draws its own "Hidden. Tap Show" prompt rather than vanishing).
     */
    private fun String.plateDrawnUnder(name: String): Boolean =
        Regex("""plate\(\s*"${Regex.escape(name)}"\s*[,)]""").containsMatchIn(this)

    /** Walks up from Gradle's working folder (`jarvis-client/app`) to the repository. */
    private fun repoFile(rel: String): File {
        var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (dir != null) {
            val f = File(dir, rel)
            if (f.isFile) return f
            dir = dir.parentFile
        }
        error("$rel not found above ${System.getProperty("user.dir")}")
    }
}
