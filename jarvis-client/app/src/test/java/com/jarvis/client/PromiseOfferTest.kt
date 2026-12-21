package com.jarvis.client

import com.jarvis.client.net.PromiseOffer
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * "Offer a reminder when you make a promise in chat" (2026-12-13): the
 * phone's half reads the PC's `/api/promise` answers and builds its bodies.
 * The words are the desktop's (jarvis-desktop/tests/promise-offer.mjs reads
 * this app's PromiseOffer.kt and compares them).
 */
class PromiseOfferTest {
    private fun obj(s: String) = Json.parseToJsonElement(s).jsonObject

    @Test
    fun `the bodies are the shapes the PC takes`() {
        assertEquals("""{"text":"I'll call the bank on Friday"}""", PromiseOffer.askBody("  I'll call the bank on Friday "))
        assertNull(PromiseOffer.askBody("   "))
        assertEquals(PromiseOffer.MAX_TEXT + 11, PromiseOffer.askBody("x".repeat(900))!!.length)
        assertEquals("""{"answer":"yes"}""", PromiseOffer.answerBody(true))
        assertEquals("""{"answer":"no"}""", PromiseOffer.answerBody(false))
        assertEquals("""{"on":false}""", PromiseOffer.switchBody(false))
    }

    @Test
    fun `a whole offer is read and anything less is not`() {
        val whole = obj(
            """{"ok":true,"offer":{"title":"call the bank","date":"2026-12-18","time":"09:00",""" +
                """"question":"Want a reminder at 9am on Friday to call the bank?"}}""",
        )
        val o = PromiseOffer.parseOffer(whole)
        assertNotNull(o)
        assertEquals("call the bank", o!!.title)
        assertEquals("2026-12-18", o.date)
        assertEquals("09:00", o.time)
        assertTrue(o.question.startsWith("Want a reminder"))
        assertNull(PromiseOffer.parseOffer(obj("""{"ok":true,"offer":null,"why":"quiet"}""")))
        assertNull(PromiseOffer.parseOffer(obj("""{"offer":{"title":"x","date":"","time":"09:00","question":"q"}}""")))
        assertNull(PromiseOffer.parseOffer(null))
    }

    @Test
    fun `the switch line says what the PC said`() {
        val on = PromiseOffer.parseStatus(obj("""{"ok":true,"on":true}"""))!!
        assertEquals("On.", PromiseOffer.switchLine(on))
        val off = PromiseOffer.parseStatus(obj("""{"ok":true,"on":false}"""))!!
        assertEquals("Off.", PromiseOffer.switchLine(off))
        val quiet = PromiseOffer.parseStatus(
            obj("""{"ok":true,"on":true,"quiet_until":1767000000,"quiet_words":"Monday"}"""),
        )!!
        assertEquals("On, quiet until Monday after a \"Not now\".", PromiseOffer.switchLine(quiet))
        assertNull(PromiseOffer.parseStatus(obj("""{"ok":true}""")))
    }

    @Test
    fun `said prefers the PC's sentence`() {
        assertEquals("Done.", PromiseOffer.said(obj("""{"said":"Done.","message":"other"}""")))
        assertEquals("other", PromiseOffer.said(obj("""{"message":"other"}""")))
        assertEquals("", PromiseOffer.said(null))
    }
}
