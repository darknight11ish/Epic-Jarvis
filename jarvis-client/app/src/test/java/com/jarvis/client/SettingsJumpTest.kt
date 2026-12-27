package com.jarvis.client

import com.jarvis.client.net.MenuLogic
import com.jarvis.client.net.MenuState
import com.jarvis.client.net.MenuView
import com.jarvis.client.ui.MenuPlaces
import com.jarvis.client.ui.SettingsJump
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Settings' six headings (2026-11-30, the owner's answer 2A) and the row list
 * behind them are held to the screen's real rows: every section on the screen
 * is listed, in the same order, under exactly one heading, and a link scrolls
 * to the row the screen really draws. Until then a "Jump to:" list of every row
 * stood at the top of the screen (settings audit, 2026-09-30).
 *
 * UI audit 2026-10-05, finding A3: that list scrolled by `SETTINGS_ITEM_INDEX`
 * positions instead, so a row that was not drawn - `settings.voice` is
 * hideable - moved every row below it and the tap landed on a DIFFERENT
 * panel, silently. The tests below hold every jump to the KEY the screen draws
 * and compute the position a hidden menu would really give, which is the
 * number the old code used and got wrong.
 */
class SettingsJumpTest {

    private val dir = "jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/"

    /**
     * A row's `item(key = ...)`: either a quoted string or a `SettingsJump`
     * constant (the search box, 2026-10-09, names `SettingsJump.SEARCH_KEY`
     * so the screen and this test cannot disagree about it). The constant's
     * value is looked up rather than repeated here.
     */
    private val ROW_KEY = Regex("item\\(key\\s*=\\s*(?:\"([\\w.-]+)\"|SettingsJump\\.(\\w+))")

    /** The constant's own value, read from `SettingsJump` itself. */
    private fun constant(name: String): String {
        val src = repoFile("jarvis-client/app/src/main/java/com/jarvis/client/ui/SettingsJump.kt").readText()
        return Regex("const val $name = \"([\\w.-]+)\"").find(src)?.groupValues?.get(1)
            ?: error("SettingsJump has no const val $name")
    }

    /** The screen's `item(key = ...)` rows, in the order they are drawn. */
    private fun rows(file: String): List<String> =
        // Quoted keys and SettingsJump constants only: a comment that says
        // `item(key = ...)` is not a row.
        ROW_KEY.findAll(repoFile(dir + file).readText())
            .map { it.groupValues[1].ifEmpty { constant(it.groupValues[2]) } }.toList()

    /**
     * The rows the screen really draws when [hidden] menus are hidden, in
     * order: a row whose own `menus.shows("<id>")` guard is false is not
     * drawn at all. Read from the source next to each `item(key = ...)`, so
     * this follows the screen rather than a second hand-kept list.
     */
    private fun drawnRows(hidden: Set<String>): List<String> {
        val src = repoFile(dir + "SettingsScreen.kt").readText()
        val at = ROW_KEY.findAll(src)
            .map { it.range.first to it.groupValues[1].ifEmpty { constant(it.groupValues[2]) } }
        return at.map { (start, key) ->
            // The guard sits just before the row; the `if` nearest to it is the one that decides.
            val before = src.substring(maxOf(0, start - 90), start)
            val guards = Regex("menus\\.shows\\(\"([\\w.-]+)\"\\)").findAll(before).map { it.groupValues[1] }.toList()
            key to guards.none { it in hidden }
        }.filter { it.second }.map { it.first }.toList()
    }

    @Test
    fun `every Settings section is listed in screen order, under exactly one heading`() {
        val real = rows("SettingsScreen.kt")
        assertEquals("jump-list", SettingsJump.LIST_KEY)
        assertTrue("SettingsScreen.kt's rows were not found", real.size > 10)
        // The search box (2026-10-09) is a row of the screen but not a
        // SECTION: it is a control, and it is never hidden by its own search
        // or listed as somewhere to jump to (SettingsSearchTest holds that).
        assertEquals("the search box is the first row", SettingsJump.SEARCH_KEY, real.first())
        val sections = real.filter {
            it != SettingsJump.LIST_KEY && it != SettingsJump.TAIL_KEY && it != SettingsJump.SEARCH_KEY
        }
        assertEquals(sections, SettingsJump.ENTRIES.map { it.key })
        assertEquals("no label is listed twice", SettingsJump.ENTRIES.size, SettingsJump.ENTRIES.map { it.label }.toSet().size)
        assertEquals("the headings hold every row once, in order", sections, SettingsJump.GROUPS.flatMap { it.rows })
    }

    @Test
    fun `each heading is drawn right above its own rows`() {
        val src = repoFile(dir + "SettingsScreen.kt").readText()
        val marks = Regex("settingsHeading\\(SettingsJump\\.([A-Z]+)\\)|" + ROW_KEY.pattern).findAll(src)
        // Walk the screen: after a heading, every row belongs to it until the next one.
        val under = linkedMapOf<String, MutableList<String>>()
        var heading: String? = null
        for (m in marks) {
            val name = m.groupValues[1]
            if (name.isNotEmpty()) {
                heading = name
                assertTrue("$name is drawn twice", name !in under)
                under[name] = mutableListOf()
            } else {
                val key = m.groupValues[2].ifEmpty { constant(m.groupValues[3]) }
                if (SettingsJump.groupOf(key) != null) {
                    under[heading ?: error("$key is above the first heading")]!!.add(key)
                }
            }
        }
        val declared = mapOf(
            "START" to SettingsJump.START,
            "TALK" to SettingsJump.TALK,
            "DAILY" to SettingsJump.DAILY,
            "ALLOWED" to SettingsJump.ALLOWED,
            "LOOK" to SettingsJump.LOOK,
            "SAFETY" to SettingsJump.SAFETY,
            "MODEL" to SettingsJump.MODEL,
        )
        assertEquals("the screen draws the headings in GROUPS' order",
            SettingsJump.GROUPS, under.keys.map { declared.getValue(it) })
        for ((name, rows) in under) assertEquals(name, declared.getValue(name).rows, rows)
    }

    @Test
    fun `seven headings, with words of their own, and keys that are no row's key`() {
        val groups = SettingsJump.GROUPS
        // The owner's names (2026-12-27), the desktop page's own.
        assertEquals(
            listOf(
                "Start and devices", "Talk and voice", "Daily help", "What Atlas may do",
                "Look", "Safety and backups", "Model and updates",
            ),
            groups.map { it.title },
        )
        assertEquals(7, groups.map { it.id }.toSet().size)
        val rowKeys = SettingsJump.ENTRIES.map { it.key }.toSet() +
            setOf(SettingsJump.SEARCH_KEY, SettingsJump.LIST_KEY, SettingsJump.TAIL_KEY)
        for (g in groups) {
            assertTrue(g.title, g.title.isNotBlank() && g.hint.isNotBlank() && g.rows.isNotEmpty())
            assertFalse("a heading key collides with a row: ${g.headingKey}", g.headingKey in rowKeys)
            // The product's name is Atlas in anything new the owner reads.
            assertFalse(g.title, g.title.contains("Jarvis"))
            assertFalse(g.hint, g.hint.contains("Jarvis"))
            for (row in g.rows) assertEquals(row, g, SettingsJump.groupOf(row))
        }
        assertEquals(null, SettingsJump.groupOf(SettingsJump.SEARCH_KEY))
        assertEquals(null, SettingsJump.groupOf("a-row-this-app-does-not-have"))
        // Every other name a link may use for a row lands under a heading too.
        for (key in MenuPlaces.SETTINGS_ALIAS.values) {
            assertTrue("$key has no heading", SettingsJump.groupOf(key) != null)
        }
    }

    @Test
    fun `headings start shut, one is open at a time, and a row needs its heading open`() {
        val src = repoFile(dir + "SettingsScreen.kt").readText()
        // Nothing is open unless a link named a row.
        assertTrue(src.contains("mutableStateOf(target?.let { SettingsJump.groupOf(it)?.id })"))
        assertTrue("tapping the open heading shuts it, tapping another moves there",
            src.contains("openGroup = if (openGroup == group.id) null else group.id"))
        assertTrue("browsing draws only the open heading's rows",
            src.contains("SettingsJump.groupOf(key)?.id == openGroup"))
        // ...so every row has to ask: a row that did not would show with all headings shut.
        for (key in SettingsJump.ENTRIES.map { it.key }) {
            val line = src.lines().single { it.contains("item(key = \"$key\")") }
            assertTrue("$key is drawn whether or not its heading is open", line.contains("drawn(\"$key\")"))
        }
        // A search shows its matches with no heading in the way.
        assertTrue(code(src.substringAfter("fun LazyListScope.settingsHeading").substringBefore("item(key"))
            .contains("if (searching) return"))
    }

    @Test
    fun `More settings hides only real rows, keeps every heading useful, and a link opens it`() {
        for (key in SettingsJump.ADVANCED) assertTrue("$key is no row", SettingsJump.groupOf(key) != null)
        for (g in SettingsJump.GROUPS) {
            assertTrue("${g.id} would open empty", g.rows.any { it !in SettingsJump.ADVANCED })
        }
        val src = repoFile(dir + "SettingsScreen.kt").readText()
        assertTrue(src.contains("(moreOpen || key !in SettingsJump.ADVANCED)"))
        assertTrue(src.contains("if (key in SettingsJump.ADVANCED) moreOpen = true"))
    }

    @Test
    fun `no jump list is left, the line under the search box names Brain, and Voice holds the hey Jarvis switches`() {
        val src = repoFile(dir + "SettingsScreen.kt").readText()
        val real = rows("SettingsScreen.kt")
        assertEquals("the line comes second, under the search box", SettingsJump.LIST_KEY, real[1])
        assertFalse("the jump list is back", src.contains("SettingsJumpList") || src.contains("\"Jump to:\""))
        assertTrue(src.substringAfter("item(key = SettingsJump.LIST_KEY)").substringBefore("settingsHeading(")
            .contains("SettingsJump.BRAIN_NOTE"))
        assertTrue(SettingsJump.BRAIN_NOTE.contains("in Brain, not here"))
        assertTrue("Voice draws the switches slot", src.contains("voiceSwitches?.let"))
        assertTrue("Picture mode gets the Look-switch button", src.contains("onOpenLookSwitch = onOpenLookSwitch"))
    }

    @Test
    fun `the index map matches the screen, item by item`() {
        val src = repoFile(dir + "SettingsScreen.kt").readText()
        val map = src.substringAfter("SETTINGS_ITEM_INDEX: Map<String, Int> = mapOf(").substringBefore("\n)")
        val declared = Regex("\"([\\w-]+)\" to (\\d+)").findAll(map).associate { it.groupValues[1] to it.groupValues[2].toInt() }
        val real = rows("SettingsScreen.kt")
        assertTrue(declared.isNotEmpty())
        for ((key, index) in declared) {
            val row = MenuPlaces.SETTINGS_ALIAS[key] ?: key
            assertEquals("$key", real.indexOf(row), index)
        }
    }

    @Test
    fun `Security's Look switch is where the button sends you`() {
        val real = rows("SecurityScreen.kt")
        // The rows that are always above "look": app-lock, live-end, approvals, private.
        assertEquals(listOf("app-lock", "live-end", "approvals", "private", "look"),
            real.filter { it in setOf("app-lock", "live-end", "approvals", "private", "look") })
        val src = repoFile(dir + "SecurityScreen.kt").readText()
        assertTrue(src.contains("4 + (if (notice != null) 1 else 0) + (if (showNoCheck) 1 else 0)"))
    }

    @Test
    fun `a hidden menu moves the screen, and the jump goes to the key not the number`() {
        val name = "settings.voice"
        assertTrue(
            "the bug's own menu must still be hideable for this test to mean anything",
            MenuLogic.menu(name)?.hide == true,
        )
        val hidden = setOf(name)
        val state = MenuState(hidden = hidden)
        // What the screen draws for real once Voice is hidden. Its own guard is
        // `menus.shows(name)`, so this is the same decision the screen makes.
        assertFalse(MenuView(state).shows(name))
        val drawn = drawnRows(hidden)
        assertEquals("one row fewer, and it is the hidden one", rows("SettingsScreen.kt").size - 1, drawn.size)
        assertFalse("Voice is not drawn", drawn.contains("voice"))
        assertTrue("the row below it still is", drawn.contains("handsfree"))

        // Which row really MOVED, and by how much - which is what this test is
        // about: a fixed number handed to `animateScrollToItem` no longer names
        // the row it used to.
        //
        // The two lists are compared directly, because a menu id and a row key
        // are different namespaces: a row's own guard names the MENU. The first
        // two versions of this check assumed otherwise and compared the wrong
        // row - first one ABOVE the hidden menu (which never moves), then, when
        // the menu id was looked up in the row-key list, the hidden row itself
        // ("voice is still on the screen", 2026-10-08).
        val full = rows("SettingsScreen.kt")
        val firstGone = full.indexOfFirst { it !in drawn }
        assertTrue("hiding $name has to remove its own row", firstGone >= 0)
        val gone = full.count { it !in drawn }
        // The first row that SURVIVES the hiding, which is the one whose
        // position moved. Indexed rather than `getOrNull`, so it is a plain
        // String for `indexOf` below.
        assertTrue("a row has to survive hiding $name", firstGone + gone < full.size)
        val wasAt = firstGone + gone
        val row = full[wasAt]
        val nowAt = drawn.indexOf(row)
        assertEquals("$row moves up by $gone when $name is hidden", wasAt - gone, nowAt)
        assertTrue(
            "the old number ($wasAt) now names ${full.getOrNull(nowAt)} rather than $row",
            wasAt != nowAt,
        )
        assertFalse("the hidden key is not drawn anywhere", drawn.contains(name))

        // The fix: the tap hands over the KEY the screen draws, so what is
        // looked up cannot drift when a row above it disappears.
        val src = repoFile(dir + "SettingsScreen.kt").readText()
        // The one tap on this screen that scrolls: "N hidden - Show".
        val handler = code(src.substringAfter("HiddenMenusLine(menus.hiddenCount) {").substringBefore("\n                        }"))
        assertTrue("the tap opens the row's heading:\n$handler", handler.contains("openFor(\"menu-visibility\")"))
        assertTrue("the tap sets the key itself:\n$handler", handler.contains("jumpTo = \"menu-visibility\""))
        assertFalse(
            "the tap must not go through a position any more:\n$handler",
            handler.contains("jumpIndex") || handler.contains("animateScrollToItem"),
        )
    }

    @Test
    fun `the scroll-by-key helper can be asked for the same row twice`() {
        val src = repoFile("jarvis-client/app/src/main/java/com/jarvis/client/ui/parts/ScrollToKey.kt").readText()
        // Tapping "Voice" again, from the bottom of the screen, has to scroll
        // again: the effect is keyed on the tick as well as the key.
        //
        // Asserted on the two pieces rather than on the whole signature line:
        // Brain's headings added an optional `onOpen` parameter (BrainScreen.kt,
        // 2026-10-10) between the tick and the callback, and a test that pinned
        // the exact text of the line would have failed for a change that has
        // nothing to do with what this test is about.
        assertTrue(
            "ScrollToKeyOnce takes a tick",
            Regex("fun ScrollToKeyOnce\\(\\s*state: LazyListState,\\s*key: String\\?,\\s*tick: Int = 0,")
                .containsMatchIn(src),
        )
        assertTrue("and the effect re-runs for it", src.contains("LaunchedEffect(key, tick)"))
        val screen = repoFile(dir + "SettingsScreen.kt").readText()
        assertTrue("Settings bumps the tick on every tap", screen.contains("jumpTick += 1"))
        assertTrue("and hands it over, with the way to open the row's heading",
            screen.contains("ScrollToKeyOnce(listState, jumpTo, tick = jumpTick, onOpen = ::openFor)"))
        // A link from outside Settings opens the heading too, or its row would not exist.
        val link = code(screen.substringAfter("if (known) target else null,").substringBefore("onDone = onSectionConsumed"))
        assertTrue(link, link.contains("onOpen = ::openFor"))
        assertTrue("a row with no menu of its own is a known place",
            screen.contains("val known = target != null && SettingsJump.groupOf(target) != null"))
    }

    /** Walks up from Gradle's working folder (`jarvis-client/app`) to the repository. */
    private fun repoFile(rel: String): File {
        var d: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (d != null) {
            val f = File(d, rel)
            if (f.isFile) return f
            d = d.parentFile
        }
        error("$rel not found above ${System.getProperty("user.dir")}")
    }

    /**
     * Just the code, with whole-line `//` comments dropped - so an assertion
     * on what the handler DOES cannot be satisfied, or broken, by the comment
     * above it that names the old call on purpose.
     */
    private fun code(text: String): String =
        text.lines().filterNot { it.trimStart().startsWith("//") }.joinToString("\n")
}
