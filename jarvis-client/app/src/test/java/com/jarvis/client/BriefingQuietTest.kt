package com.jarvis.client

import com.jarvis.client.net.Briefing
import com.jarvis.client.net.JarvisJson
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * "Less of this" on a morning briefing section (docs/JARVIS-API.md section
 * 242; net/Briefing.kt): what the phone sends, which sections it offers it
 * on, and how it reads the PC's list of hidden sections.
 */
class BriefingQuietTest {
    private fun obj(s: String) = JarvisJson.parseToJsonElement(s) as JsonObject

    private val answer = obj(
        """{"available":true,"briefing":{"id":"b1","heading":"h","missed":"",
          "sections":[{"key":"calendar","title":"Calendar","state":"ok","summary":"1 event.","items":[]},
                      {"key":"approvals","title":"Waiting for you","state":"ok","summary":"1 card.","items":[]}],
          "not_included":[],
          "quiet":[{"key":"news","title":"News feeds","until":1790000000,"until_words":"Saturday 19 December"},
                   {"title":"no key, dropped"},
                   {"key":"weather"}]},
          "setups":[]}""",
    )

    @Test
    fun theHiddenListIsReadAndARowWithoutAKeyIsDropped() {
        val b = Briefing.parse(answer)!!.briefing!!
        assertEquals(listOf("news", "weather"), b.quiet.map { it.key })
        assertEquals("News feeds, back Saturday 19 December", Briefing.quietLine(b.quiet[0]))
        // No title: the key stands in, and no "back ..." without a date.
        assertEquals("weather", Briefing.quietLine(b.quiet[1]))
    }

    @Test
    fun anOlderPcSendsNoListAndNothingNewShows() {
        val old = obj("""{"available":true,"briefing":{"id":"b1","heading":"h","missed":"","sections":[],"not_included":[]},"setups":[]}""")
        assertTrue(Briefing.parse(old)!!.briefing!!.quiet.isEmpty())
    }

    @Test
    fun approvalsAreNeverOffered() {
        val b = Briefing.parse(answer)!!.briefing!!
        assertTrue(Briefing.canQuiet(b.sections[0], b))
        assertFalse(Briefing.canQuiet(b.sections[1], b))
        val missed = b.copy(source = "missed")
        assertFalse(Briefing.canQuiet(b.sections[0], missed))
    }

    @Test
    fun theBodyIsOnlyBuiltForALengthAndKeyThePcTakes() {
        val body = obj(Briefing.quietBody("calendar", 7, "Calendar")!!)
        assertEquals("calendar", body["key"]!!.jsonPrimitive.content)
        assertEquals(7, body["days"]!!.jsonPrimitive.int)
        assertNull(Briefing.quietBody("calendar", 365, "Calendar"))
        assertNull(Briefing.quietBody("Bad Key", 1, ""))
        assertNull(obj(Briefing.quietBody("calendar", 1, "")!!)["title"])
        val show = obj(Briefing.showBody("news")!!)
        assertEquals("true", show["show"]!!.jsonPrimitive.content)
        assertNull(Briefing.showBody("../x"))
    }

    @Test
    fun theWordsAreTheDesktops() {
        assertEquals(listOf(1, 7, 30), Briefing.LESS_CHOICES.map { it.first })
        assertEquals(listOf("For a day", "For a week", "For a month"), Briefing.LESS_CHOICES.map { it.second })
        assertEquals("Less of this", Briefing.LESS_LABEL)
        assertEquals("Show again", Briefing.QUIET_SHOW)
    }
}
