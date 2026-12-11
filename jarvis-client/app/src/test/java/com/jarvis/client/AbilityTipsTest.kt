package com.jarvis.client

import com.jarvis.client.net.AbilityTips
import com.jarvis.client.net.Features
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Gentle ability tips (the owner's choice of 2026-12-11, "Tip only when it fits
 * what I'm doing"). Mirrors `jarvis-desktop/tests/ability-tips.mjs`: the same
 * rules, the same catalogue, the same words.
 */
class AbilityTipsTest {

    private val repo: File = run {
        var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (dir != null && !File(dir, "features/features.json").isFile) dir = dir.parentFile
        requireNotNull(dir) { "features/features.json not found" }
        dir
    }
    private val source = File(repo, "features/ability-tips.json")
    private val tips: List<AbilityTips.Tip> by lazy { AbilityTips.read(source.readText()) }
    private val d1 = "2026-12-11"
    private val d2 = "2026-12-12"

    @Test
    fun `the three copies of the catalogue are byte identical`() {
        val a = source.readText()
        assertEquals(a, File(repo, "jarvis-desktop/src/ability-tips.json").readText())
        assertEquals(a, File(repo, "jarvis-client/app/src/main/assets/ability-tips.json").readText())
    }

    @Test
    fun `every tip names a real feature in plain words and says Atlas not Jarvis`() {
        val features = Features.readOf(File(repo, "features/features.json").readText()).map { it.id }.toSet()
        assertEquals(tips.size, tips.map { it.id }.toSet().size)
        for (t in tips) {
            assertTrue("${t.id}: no feature ${t.feature}", t.feature in features)
            assertTrue("${t.id}: too long", t.text.length <= 160 && t.title.length <= 48)
            assertTrue("${t.id}: needs words", t.words.size >= 3)
            assertFalse("${t.id}: says Jarvis", "jarvis" in (t.title + t.text + t.tryIt).lowercase())
        }
    }

    @Test
    fun `a tip is chosen only when the words fit`() {
        val s = AbilityTips.State()
        assertNull(AbilityTips.pick(tips, s, "what is the capital of France", d1))
        assertEquals("reminder-question", AbilityTips.pick(tips, s, "remind me at six to call Sam", d1)?.id)
        assertNull(AbilityTips.pick(tips, s, "", d1))
        assertNull(AbilityTips.pick(tips, s, null, d1))
        assertEquals("ask-a-document", AbilityTips.pick(tips, s, "why does this pdf report show an error", d1)?.id)
    }

    @Test
    fun `at most one a day and never the same tip twice`() {
        var s = AbilityTips.markShown(AbilityTips.State(), "reminder-question", d1)
        assertNull(AbilityTips.pick(tips, s, "set an alarm", d1))
        assertEquals("timer-focus", AbilityTips.pick(tips, s, "set a timer", d2)?.id)
        s = AbilityTips.answer(s, "reminder-question", notForMe = true)
        assertNull(AbilityTips.pick(tips, s, "remind me tomorrow", d2))
        assertEquals(listOf("reminder-question"), s.notForMe)
        s = AbilityTips.answer(s, "timer-focus", notForMe = false)
        assertEquals(listOf("timer-focus"), s.gotIt)
        assertTrue(AbilityTips.answer(s, "timer-focus", notForMe = false) === s)
    }

    @Test
    fun `the off switch stops tips and keeps the answers`() {
        var s = AbilityTips.answer(AbilityTips.markShown(AbilityTips.State(), "timer-focus", d1), "timer-focus", false)
        s = AbilityTips.setEnabled(s, false)
        assertNull(AbilityTips.pick(tips, s, "remind me", d2))
        s = AbilityTips.setEnabled(s, true)
        assertEquals(1, s.gotIt.size)
        assertNotNull(AbilityTips.pick(tips, s, "remind me", d2))
        val reset = AbilityTips.startOver(AbilityTips.setEnabled(s, false))
        assertEquals(AbilityTips.State(enabled = false), reset)
    }

    @Test
    fun `a damaged stored value reads as fresh and the store keeps ids and a day only`() {
        for (bad in listOf("{", "null", "7", "", null)) assertEquals(AbilityTips.State(), AbilityTips.parseState(bad))
        assertFalse(AbilityTips.parseState("""{"enabled":false}""").enabled)
        val s = AbilityTips.markShown(AbilityTips.State(), "note-this", d1)
        val json = AbilityTips.stateToJson(s)
        assertEquals(s, AbilityTips.parseState(json))
        assertFalse(json.contains("secret"))
    }

    @Test
    fun `the phone wires the card and the switch and sends nothing`() {
        val ui = File(repo, "jarvis-client/app/src/main/java/com/jarvis/client/ui/screens")
        assertTrue(File(ui, "HomeScreen.kt").readText().contains("AbilityTipLine("))
        assertTrue(File(ui, "SettingsScreen.kt").readText().contains("AbilityTipsPlate()"))
        val plate = File(ui, "AbilityTipsPlate.kt").readText()
        assertFalse(Regex("JarvisRuntime|ApiResult|approve", RegexOption.IGNORE_CASE).containsMatchIn(plate))
    }
}
