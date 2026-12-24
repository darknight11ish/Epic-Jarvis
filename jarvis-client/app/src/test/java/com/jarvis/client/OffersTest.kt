package com.jarvis.client

import com.jarvis.client.net.Offers
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * When Atlas speaks up by itself, on the phone ([Offers], 2026-12-24): it
 * waits for a real pause, draws one whole offer or nothing, and its buttons
 * only carry words. What is offered, and how often, is the PC's
 * (backend/test_offers.py); the desktop half is `tests/offers.mjs`.
 */
class OffersTest {
    private fun obj(s: String) = Json.parseToJsonElement(s).jsonObject

    @Test
    fun `an offer is drawn only when it is whole`() {
        val o = Offers.parseOffer(
            obj(
                """{"ok":true,"offer":{"text":"Do you like it?","say":"Do you like it? Say keep it.",
                "buttons":[{"label":"Keep it","send":"Keep it"},{"label":"Gentler","send":"Move gently"}]}}""",
            ),
        )!!
        assertEquals("Do you like it?", o.text)
        assertEquals("Do you like it? Say keep it.", o.say)
        assertEquals(listOf("Keep it", "Move gently"), o.buttons.map { it.send })
        listOf(
            """{"ok":true,"offer":null}""",
            """{"offer":{"text":"x"}}""",
            """{"offer":{"text":"x","buttons":[{"label":"y"}]}}""",
            """{"offer":{"text":" ","buttons":[{"label":"y","send":"y"}]}}""",
            """{"offer":"x"}""",
        ).forEach { assertNull(it, Offers.parseOffer(obj(it))) }
        assertNull(Offers.parseOffer(null))
    }

    @Test
    fun `it waits for the voice and lets the moment go`() {
        fun step(same: Boolean = true, typing: Boolean = false, busy: Boolean = false, seen: Boolean = true,
            talking: Boolean = false, tries: Int = 0) = Offers.step(same, typing, busy, seen, talking, tries)
        assertEquals(Offers.Step.ASK, step())
        assertEquals(Offers.Step.GONE, step(same = false))
        assertEquals(Offers.Step.GONE, step(typing = true))
        assertEquals(Offers.Step.GONE, step(busy = true))
        assertEquals("nobody would see it, so it is not asked for", Offers.Step.GONE, step(seen = false))
        assertEquals(Offers.Step.AGAIN, step(talking = true))
        assertEquals(Offers.Step.GONE, step(talking = true, tries = Offers.AGAIN_AT_MOST))
    }

    @Test
    fun `the phone sends ids of looks and never words of the chat`() {
        val b = obj(Offers.pauseBody("chat-one-id", live = true, on = listOf("face"), off = listOf("glass"), tipsOff = false))
        assertEquals(setOf("pause", "conversation_id", "device", "live", "on", "off", "tips_off"), b.keys)
        assertEquals("[\"face\"]", b["on"].toString())
        assertEquals("[\"glass\"]", b["off"].toString())
    }

    @Test
    fun `a look they set themselves is noticed`() {
        assertEquals(emptySet<String>(), Offers.extrasChanged(true to true, false to false, true to true))
        assertEquals(setOf("glass", "job_card"), Offers.extrasChanged(true to false, true to true, false to true))
    }

    @Test
    fun `a phone where tips were off stays quiet`() {
        assertTrue(Offers.shownHere(null))
        assertTrue(Offers.shownHere("not json"))
        assertFalse(Offers.shownHere("""{"enabled":false,"seen":["a"],"lastDay":"2026-12-20"}"""))
        assertFalse(Offers.shownHere(Offers.hereJson(false)))
        assertTrue(Offers.shownHere(Offers.hereJson(true)))
    }

    @Test
    fun `the switches and the count come from the PC`() {
        assertEquals(Offers.Status(true, false, 1), Offers.parseStatus(obj("""{"questions":true,"ideas":false,"per_day":1}""")))
        assertNull(Offers.parseStatus(obj("""{"questions":true}""")))
        assertTrue(Offers.perDayLine(1).startsWith("At most one thing a day"))
        assertTrue(Offers.perDayLine(0).contains("nothing"))
        assertEquals("", Offers.perDayLine(null))
    }

    @Test
    fun `only a clear no keeps the project question back`() {
        assertFalse(Offers.mayShow(obj("""{"ok":true,"may":false}""")))
        assertTrue(Offers.mayShow(obj("""{"ok":true,"may":true}""")))
        assertTrue(Offers.mayShow(obj("{}")))
    }
}
