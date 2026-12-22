package com.jarvis.client

import com.jarvis.client.net.ApiError
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.LiveCloud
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
 * Atlas Live's cloud and speak-up options on the phone (2026-12-19;
 * `net/LiveCloud.kt`, `ui/screens/LiveCloudPlate.kt`; backend
 * `jarvis_live_cloud.py`).
 *
 * The payloads are the shape `jarvis_live_cloud.state()` writes. A change sends
 * ONE setting and ONE choice, a step toward more cloud is known as one, and an
 * answer the phone cannot read is never drawn as "everything private".
 */
class LiveCloudTest {

    private fun group(id: String, choice: String, vararg ids: String): JsonObject = buildJsonObject {
        put("id", id)
        put("label", "Label $id")
        put("choice", choice)
        put(
            "choices",
            buildJsonArray {
                ids.forEach { c -> add(buildJsonObject { put("id", c); put("words", "Words $c") }) }
            },
        )
    }

    private fun state(vararg rows: JsonObject, wired: Boolean = false): JsonObject = buildJsonObject {
        put("ok", true)
        put("settings", buildJsonArray { rows.forEach { add(it) } })
        put("wired", wired)
        put("wired_words", "Live turns do not use these settings yet.")
    }

    @Test
    fun the_route_is_the_agreed_one() {
        assertEquals("/api/live/cloud", LiveCloud.PATH)
    }

    @Test
    fun the_pcs_groups_are_read_in_its_own_words() {
        val v = LiveCloud.parse(
            state(
                group("brain", "local", "local", "free", "free_plus_paid"),
                group("speak_up", "never", "never", "pauses", "urgent"),
            ),
        )!!
        assertEquals(2, v.groups.size)
        assertEquals("Label brain", v.groups[0].label)
        assertEquals("local", v.groups[0].choice)
        assertEquals("Words free", v.groups[0].choices[1].words)
        assertEquals("Live turns do not use these settings yet.", v.notWired)
        val wired = LiveCloud.parse(state(group("brain", "local", "local", "free"), wired = true))!!
        assertNull(wired.notWired)
    }

    @Test
    fun a_later_choice_is_a_step_toward_more_cloud() {
        val v = LiveCloud.parse(state(group("brain", "free", "local", "free", "free_plus_paid")))!!
        val g = v.groups[0]
        assertTrue(LiveCloud.loosens(g, "free_plus_paid"))
        assertFalse(LiveCloud.loosens(g, "local"))
        assertFalse(LiveCloud.loosens(g, "free"))
    }

    @Test
    fun a_change_sends_one_setting_and_its_choice_only() {
        val sent = Json.parseToJsonElement(LiveCloud.body("voice", "gemini_free")).jsonObject
        assertEquals(setOf("setting", "choice"), sent.keys)
        assertEquals("voice", sent["setting"].toString().trim('"'))
        assertEquals("gemini_free", sent["choice"].toString().trim('"'))
    }

    @Test
    fun an_unreadable_answer_is_never_drawn_as_private() {
        assertNull(LiveCloud.parse(buildJsonObject { put("available", false) }))
        assertNull(LiveCloud.parse(state()))
        // The choice in force must be one of the choices.
        assertNull(LiveCloud.parse(state(group("brain", "cloud", "local", "free"))))
        assertNull(LiveCloud.parse(buildJsonObject { put("settings", "brain") }))
    }

    @Test
    fun the_reply_line_is_the_pcs_sentence_or_the_missing_words() {
        val ok = ApiResult.Ok(buildJsonObject { put("said", "Live now thinks on your PC.") })
        assertEquals("Live now thinks on your PC.", LiveCloud.replyLine(ok))
        val no = ApiResult.Ok(buildJsonObject { put("error", "You said no on the card.") })
        assertEquals("You said no on the card.", LiveCloud.replyLine(no))
        assertEquals(LiveCloud.MISSING, LiveCloud.replyLine(ApiResult.Failed(ApiError.NotFound)))
    }
}
