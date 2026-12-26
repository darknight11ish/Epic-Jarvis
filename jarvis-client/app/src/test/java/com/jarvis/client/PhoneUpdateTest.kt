package com.jarvis.client

import com.jarvis.client.net.ApiError
import com.jarvis.client.net.PhoneUpdate
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The phone's Update Atlas plate: what it reads and what it says (net/PhoneUpdate.kt). */
class PhoneUpdateTest {
    private fun json(text: String): JsonObject = Json.parseToJsonElement(text) as JsonObject

    @Test
    fun `the request body is fixed and carries nothing`() {
        assertEquals("{}", PhoneUpdate.REQUEST_BODY)
        assertEquals("/api/update/request", PhoneUpdate.REQUEST_PATH)
        assertEquals("/api/update/status", PhoneUpdate.STATUS_PATH)
    }

    @Test
    fun `a newer release is offered and the button is live only when the PC says so`() {
        val v = PhoneUpdate.view(
            json(
                """{"ok":true,"installed":"0.2.682","published":"0.2.690","newer":true,
                    "phase":"idle","what":"Nothing is running.","running":false,
                    "waiting_for_approval":false,"can_request":true,"why_not":""}""",
            ),
        )
        assertEquals("A newer Atlas is available for your PC.", PhoneUpdate.headline(v))
        assertTrue(v.canRequest)
        assertNull(PhoneUpdate.greyedWhy(v))
        assertEquals("Installed on the PC: 0.2.682 · Newest published: 0.2.690", PhoneUpdate.versions(v))
    }

    @Test
    fun `a half updated PC is said in the PC's own words, and an older PC says nothing`() {
        val words = "Your PC is half updated: its backend is 0.2.1038 and its desktop app is 0.2.1031."
        val v = PhoneUpdate.view(json("""{"ok":true,"phase":"done","out_of_step":"$words"}"""))
        assertEquals(words, v.outOfStep)
        assertNull(PhoneUpdate.view(json("""{"ok":true,"out_of_step":""}""")).outOfStep)
        assertNull(PhoneUpdate.view(json("""{"ok":true}""")).outOfStep)
    }

    @Test
    fun `a PC that does not say can_request leaves the button off`() {
        val v = PhoneUpdate.view(json("""{"ok":true,"phase":"idle"}"""))
        assertFalse(v.canRequest)
        assertEquals("I can't tell whether Atlas on your PC is up to date.", PhoneUpdate.headline(v))
    }

    @Test
    fun `an unreadable comparison is never called up to date`() {
        val v = PhoneUpdate.view(json("""{"ok":true,"newer":null,"phase":"idle"}"""))
        assertNull(v.newer)
        assertFalse(PhoneUpdate.headline(v) == "Atlas on your PC is up to date.")
    }

    @Test
    fun `a greyed button shows the PC's own reason`() {
        val v = PhoneUpdate.view(
            json(
                """{"ok":true,"newer":false,"phase":"idle","can_request":false,
                    "why_not":"Atlas is already the newest.","why_not_detail":"Nothing to do."}""",
            ),
        )
        assertEquals("Atlas on your PC is up to date.", PhoneUpdate.headline(v))
        assertEquals("Atlas is already the newest. Nothing to do.", PhoneUpdate.greyedWhy(v))
    }

    @Test
    fun `a waiting card and a running update read as in progress and offer no second ask`() {
        val waiting = PhoneUpdate.view(
            json("""{"ok":true,"phase":"idle","waiting_for_approval":true,"expires_in":90,"can_request":false}"""),
        )
        assertEquals("An update card is waiting for your yes.", PhoneUpdate.headline(waiting))
        assertNull(PhoneUpdate.greyedWhy(waiting))
        val running = PhoneUpdate.view(
            json("""{"ok":true,"phase":"patching","what":"Patching the backend.","running":true}"""),
        )
        assertTrue(running.busy)
        assertEquals("Patching the backend.", PhoneUpdate.headline(running))
    }

    @Test
    fun `a failed update says so and the last denial says nothing changed`() {
        val failed = PhoneUpdate.view(json("""{"ok":true,"phase":"failed","reason":"the installer stopped"}"""))
        assertTrue(failed.failed)
        assertEquals("The last update did not finish.", PhoneUpdate.headline(failed))
        val denied = PhoneUpdate.view(json("""{"ok":true,"phase":"idle","last":{"outcome":"denied"}}"""))
        assertEquals("The last update card was denied. Nothing changed.", PhoneUpdate.lastOutcomeWords(denied))
    }

    @Test
    fun `asking is a waiting card, a refusal is its own sentence, and neither claims an update`() {
        val ok = PhoneUpdate.describe(json("""{"ok":true,"pending":true,"message":"One card is waiting."}"""))
        assertTrue(ok.waiting)
        assertEquals("One card is waiting.", ok.text)
        val refused = PhoneUpdate.describe(json("""{"ok":false,"error":"an update is already running"}"""))
        assertFalse(refused.waiting)
        assertEquals("An update is already running", refused.text)
        val odd = PhoneUpdate.describe(json("""{"ok":true}"""))
        assertFalse(odd.waiting)
    }

    @Test
    fun `a running update says how far, and the restart gap is not an error`() {
        val refused = PhoneUpdate.describe(
            json("""{"ok":false,"error":"an update is already running on the PC","what":"Testing: 5 of 9."}"""),
        )
        assertEquals("An update is already running on the PC. Testing: 5 of 9.", refused.text)
        val busy = PhoneUpdate.view(json("""{"ok":true,"phase":"patching","running":true}"""))
        assertEquals(PhoneUpdate.GAP, PhoneUpdate.readFailed(busy, "timed out"))
        assertEquals("Couldn't read the update state: timed out", PhoneUpdate.readFailed(null, "timed out"))
    }

    @Test
    fun `a finished update that could not prove a check still says so`() {
        val done = PhoneUpdate.view(json("""{"ok":true,"phase":"done","reason":"Checks failed: schedule."}"""))
        assertEquals("Checks failed: schedule.", PhoneUpdate.endingWords(done))
        assertNull(PhoneUpdate.endingWords(PhoneUpdate.view(json("""{"ok":true,"phase":"done","ending":"ALL DONE"}"""))))
        val failed = PhoneUpdate.view(json("""{"ok":true,"phase":"failed","ending":"NOT DONE"}"""))
        assertEquals("NOT DONE", PhoneUpdate.endingWords(failed))
    }

    @Test
    fun `the screen always says it updates the PC and not the phone`() {
        assertTrue(PhoneUpdate.SCOPE.contains("does not update this phone's app"))
        assertNotNull(PhoneUpdate.failure(ApiError.NotFound))
        assertNull(PhoneUpdate.failure(ApiError.BadToken))
    }
}
