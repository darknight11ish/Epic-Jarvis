package com.jarvis.client

import com.jarvis.client.net.AutoLearn
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.KeptQuiet
import com.jarvis.client.net.MemoryFeedback
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * "Kept quiet" and "Your words" (2026-12-13; docs/JARVIS-API.md section 19):
 * the PC's `said` and `quiet` on "Saved automatically", the quiet list at
 * `?quiet=1` (only an answer that says `quiet_list: true` is one), "Bring it
 * up again" as the same feedback call with `on: false`, and the desktop's
 * words (auto-learn.js).
 */
class KeptQuietTest {

    private fun obj(json: String): JsonObject = JarvisJson.parseToJsonElement(json).jsonObject

    @Test
    fun theListReadsYourWordsAndTheQuietMarkAsThePcSendsThem() {
        val facts = AutoLearn.page(
            obj(
                """{"facts":[
                {"id":1,"text":"Prefers tea.","saved_at":1797000000,"said":"  I always drink tea  ","quiet":true},
                {"id":2,"text":"Lives in Leeds.","saved_at":1797000000,"said":"Lives in Leeds."},
                {"id":3,"text":"Has a dog.","saved_at":1797000000,"quiet":"yes","said":7}]}""",
            ),
        ).facts
        assertEquals(listOf("I always drink tea", "Lives in Leeds.", null), facts.map { it.said })
        assertEquals(listOf(true, false, false), facts.map { it.quiet })
        assertEquals("Your words: “I always drink tea”", KeptQuiet.saidLine(facts[0]))
        // Nothing new to show: the words ARE the fact, or none were kept.
        assertNull(KeptQuiet.saidLine(facts[1]))
        assertNull(KeptQuiet.saidLine(facts[2]))
    }

    @Test
    fun onlyAnAnswerThatSaysItIsTheQuietListIsOne() {
        val got = KeptQuiet.facts(
            obj("""{"quiet_list":true,"facts":[{"id":4,"text":"Sister is Ana.","said":"my sister Ana"},{"text":"x"}]}"""),
        )
        assertEquals(listOf(4L), got?.map { it.id })
        assertTrue(got!!.all { it.quiet })
        // An older PC ignores ?quiet=1 and sends the ordinary list.
        assertNull(KeptQuiet.facts(obj("""{"auto":true,"facts":[{"id":5,"text":"Not quiet."}]}""")))
        assertNull(KeptQuiet.facts(obj("""{"quiet_list":"true","facts":[]}""")))
        assertEquals("/api/memory/auto?quiet=1", KeptQuiet.PATH)
    }

    @Test
    fun bringItUpAgainIsTheSameCallWithOnFalse() {
        val body = obj(MemoryFeedback.body(9, MemoryFeedback.QUIET, null, on = false)!!)
        assertEquals("""{"id":9,"kind":"quiet","on":false}""", body.toString())
        assertFalse(body["on"].toString().toBoolean())
    }

    @Test
    fun theWordsAreTheDesktops() {
        val js = repoFile("jarvis-desktop/src/auto-learn.js").readText()
        for (words in listOf(
            KeptQuiet.SAID_LABEL, KeptQuiet.MARK, KeptQuiet.MARK_NOTE, KeptQuiet.UNQUIET_LABEL,
            KeptQuiet.UNQUIET_DONE, KeptQuiet.TITLE, KeptQuiet.NOTE, KeptQuiet.EMPTY, KeptQuiet.MISSING,
        )) {
            assertTrue("the desktop does not say: $words", js.contains("\"$words\""))
        }
    }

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
