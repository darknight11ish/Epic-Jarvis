package com.jarvis.client

import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.Quotes
import com.jarvis.client.service.NotificationIds
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Quote notifications, the phone's half (2026-12-12): reading the PC's answer,
 * showing one quote, and the two rules the owner set - no default frequency, and
 * the lock screen never shows his words.
 */
class QuotesTest {

    private fun obj(json: String): JsonObject = JarvisJson.parseToJsonElement(json).jsonObject

    // The PC's own answer, copied from backend/jarvis_quotes.py's status() on 2026-12-12.
    private val off = """{"ok": true, "enabled": false, "plan": null, "plan_words": "not chosen yet",
        "needs_plan": true, "mine": 0, "using": "built_in", "built_in": 108, "left_in_pass": 0,
        "favorites": 0, "today": [], "quiet_hours": null, "last": null, "file_unreadable": false,
        "limits": {"per_day": 12, "per_week": 50, "times": 12, "list": 20000, "text": 600, "gap_minutes": 20}}"""

    private val on = """{"ok": true, "enabled": true,
        "plan": {"mode": "random", "days": [0,1,2,3,4,5,6], "count": 3, "start": "09:00", "end": "21:00"},
        "plan_words": "3 a day at random times between 09:00 and 21:00, every day",
        "needs_plan": false, "mine": 2, "using": "mine", "built_in": 108, "left_in_pass": 1,
        "favorites": 1, "today": ["13:14", "19:07", "19:41"],
        "quiet_hours": {"start": "22:00", "end": "07:00"},
        "last": {"id": "m1", "line": "Be kind. - Ann", "favorite": true}, "file_unreadable": false,
        "limits": {"per_day": 12, "per_week": 50}}"""

    @Test
    fun `an answer with nothing chosen reads as off with no plan`() {
        val v = Quotes.read(obj(off))!!
        assertFalse(v.enabled)
        assertNull("there is no default frequency", v.plan)
        assertTrue(v.needsPlan)
        assertFalse(v.usingOwn)
        assertEquals(108, v.builtIn)
        assertNull(v.quietHours)
    }

    @Test
    fun `an answer with a plan reads every field`() {
        val v = Quotes.read(obj(on))!!
        assertTrue(v.enabled)
        assertEquals("random", v.plan!!.mode)
        assertEquals(3, v.plan!!.count)
        assertEquals(7, v.plan!!.days.size)
        assertTrue(v.usingOwn)
        assertEquals(listOf("13:14", "19:07", "19:41"), v.today)
        assertEquals("22:00 to 07:00", v.quietHours)
        assertEquals("Be kind. - Ann", v.last)
        assertTrue(v.lastFavorite)
    }

    @Test
    fun `an older PC's answer is not a quotes answer`() {
        assertNull(Quotes.read(obj("""{"ok": true}""")))
        assertNull(Quotes.read(null))
    }

    @Test
    fun `a sent event becomes one quote, and anything else does not`() {
        val sent = Quotes.sentFrom(obj("""{"state":"sent","id":"m1","text":"Be kind. - Ann","favorite":false,"asked":true,"at":1.0}"""))!!
        assertEquals("m1", sent.id)
        assertEquals("Be kind. - Ann", sent.text)
        assertFalse(sent.favorite)
        assertNull(Quotes.sentFrom(obj("""{"state":"other","id":"m1","text":"x"}""")))
        assertNull("an id the PC never hands out is refused",
            Quotes.sentFrom(obj("""{"state":"sent","id":"../x","text":"x"}""")))
        assertNull(Quotes.sentFrom(obj("""{"state":"sent","id":"m1"}""")))
    }

    @Test
    fun `the lock screen never shows the quote`() {
        val sent = Quotes.Sent("m1", "Be kind. - Ann", false)
        assertEquals("Be kind. - Ann", Quotes.notification(sent, locked = false).second)
        val locked = Quotes.notification(sent, locked = true).second
        assertEquals(Quotes.LOCK_SCREEN, locked)
        assertFalse(locked.contains("kind"))
    }

    @Test
    fun `a plan body carries the fields its mode needs`() {
        val random = obj(Quotes.planBody(Quotes.Plan("random", listOf(5, 6), count = 2, start = "10:00", end = "20:00"), true))
        val p = random["plan"]!!.jsonObject
        assertEquals("\"random\"", p["mode"].toString())
        assertEquals("2", p["count"].toString())
        assertNull("random times carry no fixed times", p["times"])
        assertEquals("true", random["enabled"].toString())

        val times = obj(Quotes.planBody(Quotes.Plan("times", times = listOf("08:00", "18:00")), null))
        val t = times["plan"]!!.jsonObject
        assertNotNull(t["times"])
        assertNull(t["count"])
        assertNull("leaving the switch alone sends no switch", times["enabled"])

        val offOnly = obj(Quotes.planBody(null, false))
        assertNull(offOnly["plan"])
        assertEquals("false", offOnly["enabled"].toString())
    }

    @Test
    fun `times are cleaned to what the PC accepts`() {
        assertEquals("08:00", Quotes.cleanTime("8:00"))
        assertEquals("18:30", Quotes.cleanTime(" 18:30 "))
        assertNull(Quotes.cleanTime("25:00"))
        assertNull(Quotes.cleanTime("8am"))
    }

    @Test
    fun `quote ids are only the PC's own two shapes`() {
        assertTrue(Quotes.validId("m12"))
        assertTrue(Quotes.validId("c0"))
        assertFalse(Quotes.validId(null))
        assertFalse(Quotes.validId("x1"))
        assertFalse(Quotes.validId("m"))
    }

    @Test
    fun `a refusal to turn on without a plan is noticed`() {
        assertTrue(Quotes.needsPlan(obj("""{"ok": false, "needs_plan": true, "error": "Choose how often first."}""")))
        assertEquals("Choose how often first.",
            Quotes.said(obj("""{"ok": false, "error": "Choose how often first."}"""), "x"))
    }

    @Test
    fun `favourites read as id and line`() {
        val f = Quotes.favoritesOf(obj("""{"ok": true, "favorites": [{"id":"m1","text":"Be kind.","author":"Ann","line":"Be kind. - Ann"}]}"""))
        assertEquals(listOf("m1" to "Be kind. - Ann"), f)
    }

    @Test
    fun `the quote notice has its own id`() {
        assertTrue(NotificationIds.ALL.any { it.first == "QUOTE" && it.second == NotificationIds.QUOTE })
    }

    @Test
    fun `the plate never picks a frequency for the owner`() {
        val plate = repoFile("jarvis-client/app/src/main/java/com/jarvis/client/ui/screens/QuotesPlate.kt").readText()
        // Turning on with no plan opens the chooser instead of saving one.
        assertTrue(plate.contains("if (on && v.plan == null)"))
        assertTrue(plate.contains("choosing = true"))
        assertFalse("the assistant's name is Atlas", plate.contains("Jarvis uses"))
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
