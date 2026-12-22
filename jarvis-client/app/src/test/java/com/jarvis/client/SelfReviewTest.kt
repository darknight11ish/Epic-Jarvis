package com.jarvis.client

import com.jarvis.client.net.SelfReview
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.put
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Atlas's self-review on the phone (2026-12-21; `net/SelfReview.kt`,
 * `ui/screens/SelfReviewPlate.kt`; backend `jarvis_review_runner.py`).
 * Suggestions only: no action sends anything but run, stop, mark or mode.
 */
class SelfReviewTest {
    private fun state(running: Boolean = false): JsonObject = buildJsonObject {
        put("ok", true)
        put("running", running)
        put("line", "No self-review has run yet.")
        put("auto", buildJsonObject {
            put("keyboard_seen", false)
            put("words", buildJsonObject { put("keyboard_unseen", "Windows would not say.") })
            put("switches", buildJsonArray {
                add(buildJsonObject {
                    put("id", "quiet_idle"); put("title", "In quiet hours"); put("detail", "d")
                    put("on", true)
                })
            })
        })
        put("findings", buildJsonArray {
            add(buildJsonObject {
                put("id", "abc"); put("title", "T"); put("detail", "d")
                put("suggestion", "s"); put("mark", "want")
            })
        })
    }

    @Test fun theRouteIsTheAgreedOne() {
        assertEquals("/api/self_review", SelfReview.PATH)
    }

    @Test fun aRealAnswerIsReadWithTheModesAndTheSuggestions() {
        val v = SelfReview.parse(state())!!
        assertFalse(v.running)
        assertEquals("quiet_idle", v.modes.single().id)
        assertTrue(v.modes.single().on)
        assertTrue(v.findings.single().wanted)
        assertEquals("Windows would not say.", v.keyboardUnseen)
    }

    @Test fun anAnswerThePhoneCannotReadIsNeverDrawn() {
        assertNull(SelfReview.parse(buildJsonObject { put("findings", buildJsonArray { }) }))
        assertNull(SelfReview.parse(buildJsonObject {
            put("running", "no"); put("findings", buildJsonArray { })
        }))
        assertNull(SelfReview.parse(buildJsonObject { put("available", false) }))
    }

    @Test fun eachActionSendsOnlyItsOwnFields() {
        assertEquals("""{"do":"run"}""", SelfReview.runBody())
        assertEquals("""{"do":"stop"}""", SelfReview.stopBody())
        val mark = Json.parseToJsonElement(SelfReview.markBody("abc", "no")).jsonObject
        assertEquals(setOf("do", "id", "mark"), mark.keys)
        val mode = Json.parseToJsonElement(SelfReview.modeBody("any_idle", true)).jsonObject
        assertEquals(setOf("do", "mode", "on"), mode.keys)
    }
}
