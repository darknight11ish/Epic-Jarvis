package com.jarvis.client

import com.jarvis.client.net.AboutCard
import com.jarvis.client.net.ApiError
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.MemoryShared
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * The "About you" card on the phone (the owner's choice, 2026-12-06;
 * [AboutCard]). The bodies are the ones `backend/jarvis_about_card.py`
 * `handle_get` / `handle_post` send (backend/test_about_you.py runs them).
 */
class AboutCardTest {

    private fun obj(json: String) = JarvisJson.parseToJsonElement(json) as JsonObject

    @Test
    fun theWordsAreBothAppsWordForWord() {
        // The desktop's copy (jarvis-desktop/src/about-card.js) says the same.
        val js = repoFile("jarvis-desktop/src/about-card.js").readText()
        val flat = Regex("\"\\s*\\+\\s*\"").replace(js, "")
        val words = listOf(
            AboutCard.TITLE, AboutCard.UNDER, AboutCard.ON_NOTE, AboutCard.OFF_NOTE,
            AboutCard.TURN_ON, AboutCard.TURN_OFF, AboutCard.MAKE_DRAFT, AboutCard.DRAFT_TITLE,
            AboutCard.DRAFT_ADD, AboutCard.DRAFT_REMOVE, AboutCard.USE_IT, AboutCard.NOT_NOW,
            AboutCard.EMPTY, AboutCard.WHY, AboutCard.WHY_HIDE, AboutCard.REMOVE,
            AboutCard.LOCAL_ONLY, AboutCard.CONFIRMED_ON, AboutCard.NEVER_CONFIRMED,
            AboutCard.ADD_PLACEHOLDER, AboutCard.SECTION_PLACEHOLDER, AboutCard.ADD_LINE,
            AboutCard.CHECK_TITLE, AboutCard.CHECK_DETAIL, AboutCard.STILL_RIGHT,
            AboutCard.NOT_ANY_MORE, AboutCard.CHECK_LATER, AboutCard.CHECK_DONE_NOTE,
            AboutCard.SAID_ON, AboutCard.SAID_OFF, AboutCard.SAID_DRAFT_MADE,
            AboutCard.SAID_DRAFT_NONE, AboutCard.SAID_APPROVED, AboutCard.SAID_REJECTED,
            AboutCard.SAID_ADDED, AboutCard.SAID_REMOVED, AboutCard.SAID_RIGHT,
            AboutCard.SAID_GONE, AboutCard.SAID_LATER, AboutCard.MISSING,
        )
        for (w in words) {
            assertTrue("the desktop does not say: $w", flat.contains("\"${w.replace("\"", "\\\"")}\""))
        }
        // The two apps say it is never more than five lines.
        assertEquals(5, AboutCard.CHECK_MAX)
        assertTrue(flat.contains(".slice(0, 5)"))
        // Nothing the owner reads says "Jarvis".
        for (w in words) assertFalse("says Jarvis: $w", w.contains("Jarvis", ignoreCase = true))
    }

    @Test
    fun theCardIsReadWordForWord() {
        val v = AboutCard.parse(obj("""{"about":["a"],"enabled":true,
            "lines":[
              {"text":"Works nights","by":"you","section":"Career","why":"You wrote it","confirmed":1790000000.5,"local_only":false},
              {"text":"Takes a daily pill","by":"fact","section":"Health","why":"From a fact","confirmed":0,"local_only":true},
              {"text":"  "},
              {"by":"you"},
              {"text":"No section here"}],
            "sections":["Career","Health"," ",7],
            "draft":["x"],"change":{"added":["Likes tea"],"removed":["Old line",""]},
            "check":{"due":true,"items":[
              {"text":"Works nights","section":"Career"},{"text":""},{"text":"a"},{"text":"b"},
              {"text":"c"},{"text":"d"},{"text":"e"}]}}"""))!!
        assertTrue(v.enabled)
        assertEquals(3, v.lines.size)
        assertEquals("you", v.lines[0].by)
        assertEquals("Career", v.lines[0].section)
        assertTrue(v.lines[1].localOnly)
        assertEquals("Everyday", v.lines[2].section)
        assertEquals(listOf("Career", "Health"), v.sections)
        assertEquals(listOf("Works nights"), v.under("Career").map { it.text })
        assertEquals(AboutCard.Change(listOf("Likes tea"), listOf("Old line")), v.draft)
        assertTrue(v.checkDue)
        // At most five lines in one weekly check.
        assertEquals(5, v.checkItems.size)
        assertEquals("Works nights", v.checkItems[0].text)
    }

    @Test
    fun anAnswerThatIsNotTheCardIsNotRead() {
        assertNull(AboutCard.parse(obj("""{"facts":[]}""")))
        val bare = AboutCard.parse(obj("""{"about":[]}"""))!!
        assertFalse(bare.enabled)
        assertTrue(bare.lines.isEmpty())
        assertNull(bare.draft)
        assertFalse(bare.checkDue)
        // An empty draft is no draft.
        assertNull(AboutCard.parse(obj("""{"about":[],"draft":[],"change":{"added":[],"removed":[]}}"""))!!.draft)
    }

    @Test
    fun aPcWithoutTheCardIsRecognised() {
        assertTrue(AboutCard.missing(ApiError.NotFound))
        assertTrue(AboutCard.missing(ApiError.Server(501, "")))
        assertFalse(AboutCard.missing(ApiError.Server(500, "")))
        assertFalse(AboutCard.missing(ApiError.BadToken))
    }

    @Test
    fun oneActionPerRequestAndOnlyWhatItTakes() {
        assertEquals("/api/about", AboutCard.PATH)
        assertEquals("""{"action":"switch","enabled":true}""", AboutCard.body(AboutCard.SWITCH, enabled = true))
        assertNull(AboutCard.body(AboutCard.SWITCH))
        for (a in listOf(AboutCard.PROPOSE, AboutCard.APPROVE, AboutCard.REJECT,
            AboutCard.CHECK_LATER_ACTION, AboutCard.CHECK_DONE)) {
            assertEquals("""{"action":"$a"}""", AboutCard.body(a, text = "ignored"))
        }
        assertEquals("""{"action":"add","text":"Likes tea"}""", AboutCard.body(AboutCard.ADD, text = " Likes tea "))
        assertEquals(
            """{"action":"add","text":"Likes tea","section":"Food"}""",
            AboutCard.body(AboutCard.ADD, text = "Likes tea", section = " Food "),
        )
        assertEquals(
            """{"action":"add","text":"Likes tea"}""",
            AboutCard.body(AboutCard.ADD, text = "Likes tea", section = "  "),
        )
        assertNull(AboutCard.body(AboutCard.ADD, text = "   "))
        assertEquals("""{"action":"remove","text":"Old line"}""", AboutCard.body(AboutCard.REMOVE_LINE, text = "Old line"))
        assertNull(AboutCard.body(AboutCard.REMOVE_LINE))
        assertEquals(
            """{"action":"check_answer","text":"Works nights","still_right":false}""",
            AboutCard.body(AboutCard.CHECK_ANSWER, text = "Works nights", stillRight = false),
        )
        assertNull(AboutCard.body(AboutCard.CHECK_ANSWER, text = "Works nights"))
        assertNull(AboutCard.body(AboutCard.CHECK_ANSWER, stillRight = true))
        // An action this app does not send is never built - there is no "style" button here.
        assertNull(AboutCard.body("style", text = "x"))
        assertNull(AboutCard.body("delete_everything"))
    }

    @Test
    fun theSentenceIsTheTruth() {
        fun reply(code: Int, json: String?) = MemoryShared.Reply(code, json?.let { obj(it) })
        val done = AboutCard.doneLine(AboutCard.APPROVE)
        assertEquals(true to "The card is updated.", AboutCard.said(reply(200, """{"ok":true}"""), done))
        // A 200 that says ok:false did not apply.
        val no = AboutCard.said(reply(200, """{"ok":false,"error":"nothing to approve"}"""), done)
        assertFalse(no.first)
        assertTrue(no.second.startsWith("Not changed. "))
        assertFalse(AboutCard.said(reply(409, """{"ok":false}"""), done).first)
        assertEquals(false to AboutCard.TOO_OLD, AboutCard.said(reply(404, null), done))
        assertEquals(false to AboutCard.TOO_OLD, AboutCard.said(reply(501, null), done))
        assertEquals(false to AboutCard.NOT_RUNNING, AboutCard.said(reply(503, null), done))
        val odd = AboutCard.said(reply(500, null), done)
        assertFalse(odd.first)
        assertTrue(odd.second.contains("500"))
        // The words after each action.
        assertEquals("The card is on.", AboutCard.doneLine(AboutCard.SWITCH, enabled = true))
        assertEquals("The card is off. Your lines are kept.", AboutCard.doneLine(AboutCard.SWITCH, enabled = false))
        assertEquals("A draft is ready for you to look at.", AboutCard.doneLine(AboutCard.PROPOSE, madeDraft = true))
        assertEquals("Nothing new to add.", AboutCard.doneLine(AboutCard.PROPOSE, madeDraft = false))
        assertEquals("Thanks.", AboutCard.doneLine(AboutCard.CHECK_ANSWER, right = true))
        assertEquals("Removed. Atlas will not use that any more.", AboutCard.doneLine(AboutCard.CHECK_ANSWER, right = false))
        assertTrue(AboutCard.madeDraft(reply(200, """{"ok":true,"changed":true}""")))
        assertFalse(AboutCard.madeDraft(reply(200, """{"ok":true,"changed":false}""")))
    }

    @Test
    fun aLineSaysWhenItWasLastConfirmed() {
        assertEquals("not confirmed yet", AboutCard.confirmedWords(0.0))
        assertEquals("not confirmed yet", AboutCard.confirmedWords(Double.NaN))
        val said = AboutCard.confirmedWords(1790000000.0)
        assertTrue(said, said.startsWith("last confirmed "))
        assertTrue(said, said.endsWith("2026"))
        assertNotNull(said)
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
