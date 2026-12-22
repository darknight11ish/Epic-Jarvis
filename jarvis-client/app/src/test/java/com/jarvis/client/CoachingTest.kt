package com.jarvis.client

import com.jarvis.client.net.Coaching
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * "Coaching" on the phone (net/Coaching.kt, ui/screens/CoachingPlate.kt; backend
 * jarvis_coaching.py). The payload below is the SHAPE `jarvis_coaching.state()`
 * writes: `ok`, `push`, `choices` of {id, label, why}, `paused`, `paused_until`,
 * `max_pause_days` and `status`. The phone draws what the PC sends, sends ONE
 * change per tap, and refuses a position or pause length the PC would refuse.
 */
class CoachingTest {
    private fun obj(text: String): JsonObject = Json.parseToJsonElement(text) as JsonObject

    private val answer = obj(
        """{"ok": true, "push": "gentle", "default": "gentle", "title": "Coaching",
          "choices": [
            {"id": "off", "label": "Off - no coaching nudges", "why": "Quiet."},
            {"id": "gentle", "label": "Gentle (default)", "why": "As before."},
            {"id": "firm", "label": "Firm", "why": "One week."},
            {"id": "loud", "label": "Not ours", "why": "A newer PC."}
          ],
          "paused": false, "paused_until": null, "max_pause_days": 90,
          "quiet": false, "status": "Coaching is gentle."}""",
    )

    @Test
    fun drawsThePcsDialAndSkipsAPositionItCannotSend() {
        val v = Coaching.view(answer)
        assertTrue(v.available)
        assertEquals("gentle", v.push)
        assertEquals(listOf("off", "gentle", "firm"), v.choices.map { it.id })
        assertFalse(v.paused)
        assertNull(v.pausedUntil)
        assertEquals("Coaching is gentle.", v.status)
    }

    @Test
    fun aPauseWithAnEndDayIsRead() {
        val v = Coaching.view(
            obj(
                """{"ok": true, "push": "firm", "paused": true, "paused_until": "2026-12-20",
                  "choices": [{"id": "firm", "label": "Firm", "why": ""}]}""",
            ),
        )
        assertTrue(v.available)
        assertTrue(v.paused)
        assertEquals("2026-12-20", v.pausedUntil)
    }

    @Test
    fun anythingOutsideThePcsShapeIsNeverAGuess() {
        assertFalse(Coaching.view(null).available)
        assertFalse(Coaching.view(obj("""{"ok": false, "push": "gentle", "paused": false, "choices": []}""")).available)
        assertFalse(Coaching.view(obj("""{"ok": true, "push": "gentle", "choices": []}""")).available)
        assertFalse(
            Coaching.view(
                obj("""{"ok": true, "push": "loud", "paused": false, "choices": [{"id": "off", "label": "Off"}]}"""),
            ).available,
        )
    }

    @Test
    fun aTapSendsExactlyOneChange() {
        val v = Coaching.view(answer)
        assertEquals("""{"push":"firm"}""", Coaching.pushBody(v, "firm"))
        assertNull(Coaching.pushBody(v, "loud"))
        assertEquals("""{"pause":true,"days":7}""", Coaching.pauseBody(v, 7))
        assertEquals("""{"pause":true}""", Coaching.pauseBody(v, null))
        assertNull(Coaching.pauseBody(v, 0))
        assertNull(Coaching.pauseBody(v, 91))
        assertEquals("""{"pause":false}""", Coaching.RESUME_BODY)
    }

    @Test
    fun thePauseButtonsSayTheirLengthInWords() {
        assertEquals(listOf("Today", "A week", "Until I turn it back on"), Coaching.PAUSE_DAYS.map(Coaching::pauseLabel))
    }

    @Test
    fun theRouteIsTheOneThePcAndTheDesktopUse() {
        assertEquals("/api/coaching", Coaching.PATH)
    }
}
